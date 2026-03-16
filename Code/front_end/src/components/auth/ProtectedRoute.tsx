"use client";

/**
 * ProtectedRoute.tsx
 * ─────────────────────────────────────────────────────────────────────────────
 * A declarative wrapper that enforces auth & permission gates at the route or
 * component level.
 *
 * Usage examples:
 *
 *   // 1. Require authentication only
 *   <ProtectedRoute>
 *     <DashboardPage />
 *   </ProtectedRoute>
 *
 *   // 2. Require a specific permission
 *   <ProtectedRoute requiredPermissions={["audit.read"]}>
 *     <AuditLogsPage />
 *   </ProtectedRoute>
 *
 *   // 3. Require at least one of several roles
 *   <ProtectedRoute requiredRoles={["super_admin", "policy_analyst"]}>
 *     <AdminPanel />
 *   </ProtectedRoute>
 *
 *   // 4. Render a custom fallback instead of redirecting
 *   <ProtectedRoute
 *     requiredPermissions={["regulation.upload"]}
 *     fallback={<p>You don't have upload access.</p>}
 *   >
 *     <UploadButton />
 *   </ProtectedRoute>
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { ShieldAlert, Loader2 } from "lucide-react";

import { useAuth } from "@/contexts/AuthContext";
import type { Permission, Role } from "@/types/auth";

// ─── Props ────────────────────────────────────────────────────────────────────

interface ProtectedRouteProps {
  children: React.ReactNode;
  /** All listed permissions must be present (AND logic). */
  requiredPermissions?: Permission[];
  /** At least one of the listed roles must be present (OR logic). */
  requiredRoles?: Role[];
  /**
   * What to render when the user is authenticated but lacks the required
   * permission/role.  Defaults to a "403 – Forbidden" inline card.
   * Set to `null` to render nothing (silently hide content).
   */
  fallback?: React.ReactNode;
  /** Redirect path when the user is not authenticated. Defaults to "/login". */
  redirectTo?: string;
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function ProtectedRoute({
  children,
  requiredPermissions = [],
  requiredRoles       = [],
  fallback,
  redirectTo          = "/login",
}: ProtectedRouteProps) {
  const router = useRouter();
  const { isLoading, isAuthenticated, hasPermission, hasAnyRole } = useAuth();

  // Redirect unauthenticated users as soon as the auth state is known
  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace(redirectTo);
    }
  }, [isLoading, isAuthenticated, router, redirectTo]);

  // ── Loading state ─────────────────────────────────────────────────────────

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-surface-muted">
        <Loader2 className="h-8 w-8 animate-spin text-brand-700" />
      </div>
    );
  }

  // ── Not authenticated ─────────────────────────────────────────────────────

  if (!isAuthenticated) {
    // The useEffect above handles the redirect; render nothing in the meantime
    return null;
  }

  // ── Permission check ──────────────────────────────────────────────────────

  const permissionFailed =
    requiredPermissions.length > 0 && !hasPermission(...requiredPermissions);

  const roleFailed =
    requiredRoles.length > 0 && !hasAnyRole(...requiredRoles);

  if (permissionFailed || roleFailed) {
    // If a custom fallback is explicitly supplied (including `null`) use it
    if (fallback !== undefined) {
      return <>{fallback}</>;
    }
    // Default 403 forbidden card
    return <ForbiddenCard />;
  }

  return <>{children}</>;
}

// ─── Default 403 card ─────────────────────────────────────────────────────────

function ForbiddenCard() {
  return (
    <div
      role="alert"
      aria-live="assertive"
      className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center"
    >
      <div className="rounded-full bg-brand-50 p-5">
        <ShieldAlert className="h-12 w-12 text-brand-700" aria-hidden="true" />
      </div>
      <h2 className="text-xl font-semibold text-slate-800">
        Access Restricted
      </h2>
      <p className="max-w-sm text-sm text-slate-500">
        You do not have the required permissions to view this page. Please
        contact your administrator if you believe this is an error.
      </p>
    </div>
  );
}
