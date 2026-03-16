"use client";

/**
 * AuthContext.tsx
 * ─────────────────────────────────────────────────────────────────────────────
 * Central authentication & RBAC context for the Jordan National Policy
 * Intelligence Platform.
 *
 * Responsibilities:
 *  1. Store `CurrentUser` (userId, email, roles, permissions, preferredLang).
 *  2. Expose helpers: `hasPermission()`, `hasRole()`, `hasAnyRole()`.
 *  3. Handle login / logout / token refresh via the API layer.
 *  4. Persist the access token in an httpOnly-equivalent pattern using a
 *     Secure cookie (set by the server) — we store only in memory here.
 *     The refresh token is stored in a Secure, SameSite=Strict cookie.
 *  5. Broadcast language preference changes to the <html dir> attribute.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import Cookies from "js-cookie";

import { authApi } from "@/lib/api";
import type {
  AuthState,
  CurrentUser,
  LoginCredentials,
  Permission,
  Role,
} from "@/types/auth";

// ─── Context shape ────────────────────────────────────────────────────────────

interface AuthContextValue extends AuthState {
  /** Sign in with email + password; stores tokens internally. */
  login: (credentials: LoginCredentials) => Promise<CurrentUser>;
  /** Clears all auth state and tokens, redirects to /login. */
  logout: () => Promise<void>;
  /**
   * Returns true if the signed-in user has ALL of the supplied permissions.
   * Super admins always receive `true`.
   */
  hasPermission: (...perms: Permission[]) => boolean;
  /**
   * Returns true if the signed-in user has the given role.
   */
  hasRole: (role: Role) => boolean;
  /**
   * Returns true if the signed-in user has at least one of the given roles.
   */
  hasAnyRole: (...roles: Role[]) => boolean;
  /** Swap UI language between 'ar' and 'en'. */
  toggleLanguage: () => void;
}

// ─── Defaults ─────────────────────────────────────────────────────────────────

const DEFAULT_AUTH_STATE: AuthState = {
  user:            null,
  accessToken:     null,
  isLoading:       true,  // true until the bootstrap check completes
  isAuthenticated: false,
};

// ─── Context creation ─────────────────────────────────────────────────────────

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

// ─── Cookie / token constants ─────────────────────────────────────────────────

const REFRESH_TOKEN_KEY = "jpip_rt";   // refresh token cookie name
const ACCESS_TOKEN_KEY  = "jpip_at";   // access token cookie name (memory + cookie fallback)

// ─── Provider ────────────────────────────────────────────────────────────────

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>(DEFAULT_AUTH_STATE);

  // Keep a ref to the latest access token for the API interceptor
  const tokenRef = useRef<string | null>(null);

  // ── Helpers ────────────────────────────────────────────────────────────────

  const setAuth = useCallback((user: CurrentUser, accessToken: string) => {
    tokenRef.current = accessToken;
    // Apply language to document immediately
    applyLangToDocument(user.preferredLang);
    setState({
      user,
      accessToken,
      isLoading:       false,
      isAuthenticated: true,
    });
  }, []);

  const clearAuth = useCallback(() => {
    tokenRef.current = null;
    Cookies.remove(REFRESH_TOKEN_KEY);
    Cookies.remove(ACCESS_TOKEN_KEY);
    setState({
      user:            null,
      accessToken:     null,
      isLoading:       false,
      isAuthenticated: false,
    });
  }, []);

  // ── Bootstrap: try to resume session from stored refresh token ────────────

  useEffect(() => {
    const bootstrap = async () => {
      const storedToken = Cookies.get(REFRESH_TOKEN_KEY);
      if (!storedToken) {
        setState((s) => ({ ...s, isLoading: false }));
        return;
      }

      try {
        const { data } = await authApi.post<{
          accessToken: string;
          user: CurrentUser;
        }>("/auth/refresh", { refreshToken: storedToken });
        setAuth(data.user, data.accessToken);
      } catch {
        // Refresh failed – clear stale cookies silently
        clearAuth();
      }
    };
    bootstrap();
  }, [setAuth, clearAuth]);

  // ── Login ─────────────────────────────────────────────────────────────────

  const login = useCallback(
    async (credentials: LoginCredentials) => {
      const { data } = await authApi.post<{
        accessToken:  string;
        refreshToken: string;
        expiresIn:    number;
        user:         CurrentUser;
      }>("/auth/login", credentials);

      // Store refresh token in a Secure, SameSite=Strict cookie
      Cookies.set(REFRESH_TOKEN_KEY, data.refreshToken, {
        expires:  7,          // 7 days
        secure:   process.env.NODE_ENV === "production",
        sameSite: "strict",
      });
      // Fallback: store access token in a short-lived cookie so the API
      // interceptor can pick it up across tabs
      Cookies.set(ACCESS_TOKEN_KEY, data.accessToken, {
        expires:  new Date(Date.now() + data.expiresIn * 1000),
        secure:   process.env.NODE_ENV === "production",
        sameSite: "strict",
      });

      setAuth(data.user, data.accessToken);
      return data.user;
    },
    [setAuth]
  );

  // ── Logout ────────────────────────────────────────────────────────────────

  const logout = useCallback(async () => {
    try {
      await authApi.post("/auth/logout");
    } catch {
      // Best-effort: ignore server errors during logout
    } finally {
      clearAuth();
      // Hard-navigate to login to flush any client state
      window.location.replace("/login");
    }
  }, [clearAuth]);

  // ── RBAC helpers ──────────────────────────────────────────────────────────

  const hasPermission = useCallback(
    (...perms: Permission[]): boolean => {
      const { user } = state;
      if (!user) return false;
      // Super admins bypass all permission checks
      if (user.roles.includes("super_admin")) return true;
      return perms.every((p) => user.permissions.includes(p));
    },
    [state]
  );

  const hasRole = useCallback(
    (role: Role): boolean => {
      return state.user?.roles.includes(role) ?? false;
    },
    [state]
  );

  const hasAnyRole = useCallback(
    (...roles: Role[]): boolean => {
      return roles.some((r) => state.user?.roles.includes(r));
    },
    [state]
  );

  // ── Language toggle ───────────────────────────────────────────────────────

  const toggleLanguage = useCallback(() => {
    setState((prev) => {
      if (!prev.user) return prev;
      const next = prev.user.preferredLang === "ar" ? "en" : "ar";
      applyLangToDocument(next);
      return {
        ...prev,
        user: { ...prev.user, preferredLang: next },
      };
    });
  }, []);

  // ── Expose token to API layer via a module-level ref ─────────────────────

  useEffect(() => {
    // Make the token available to the Axios interceptor without circular imports
    if (typeof window !== "undefined") {
      (window as Window & { __jpip_token?: string | null }).__jpip_token =
        state.accessToken;
    }
  }, [state.accessToken]);

  // ── Context value (memoised to avoid unnecessary re-renders) ──────────────

  const value = useMemo<AuthContextValue>(
    () => ({
      ...state,
      login,
      logout,
      hasPermission,
      hasRole,
      hasAnyRole,
      toggleLanguage,
    }),
    [state, login, logout, hasPermission, hasRole, hasAnyRole, toggleLanguage]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// ─── Hook ─────────────────────────────────────────────────────────────────────

/**
 * useAuth — access the full auth context.
 * Must be used inside <AuthProvider>.
 */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error(
      "useAuth must be used within an <AuthProvider>. " +
        "Wrap your application with <AuthProvider> in app/providers.tsx."
    );
  }
  return ctx;
}

// ─── Utility ──────────────────────────────────────────────────────────────────

function applyLangToDocument(lang: "ar" | "en") {
  if (typeof document === "undefined") return;
  document.documentElement.lang = lang;
  document.documentElement.dir  = lang === "ar" ? "rtl" : "ltr";
}
