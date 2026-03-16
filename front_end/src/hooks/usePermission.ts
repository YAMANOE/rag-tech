/**
 * usePermission.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Fine-grained RBAC hooks for conditional rendering of UI elements such as
 * buttons, menu items, and form fields — without full route blocking.
 *
 * Pair with <ProtectedRoute> for route-level guarding, and use these hooks
 * for element-level gating within a page.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { useAuth } from "@/contexts/AuthContext";
import type { Permission, Role } from "@/types/auth";

// ─── usePermission ────────────────────────────────────────────────────────────

/**
 * Returns a boolean indicating whether the current user has ALL of the
 * specified permissions.
 *
 * @example
 *   const canUpload = usePermission("regulation.upload");
 *   return canUpload ? <UploadButton /> : null;
 */
export function usePermission(...permissions: Permission[]): boolean {
  const { hasPermission } = useAuth();
  return hasPermission(...permissions);
}

// ─── useRole ──────────────────────────────────────────────────────────────────

/**
 * Returns true if the current user has at least one of the specified roles.
 *
 * @example
 *   const isAdmin = useRole("super_admin");
 */
export function useRole(...roles: Role[]): boolean {
  const { hasAnyRole } = useAuth();
  return hasAnyRole(...roles);
}

// ─── useGate ──────────────────────────────────────────────────────────────────

/**
 * Composite hook combining permission AND role checks.
 * All supplied permissions must match AND at least one role must match.
 * Omit either array to skip that check.
 *
 * @example
 *   const { allowed, loading } = useGate({
 *     permissions: ["admin.users.write"],
 *     roles:       ["super_admin", "policy_analyst"],
 *   });
 *   if (loading) return <Spinner />;
 *   return allowed ? <EditUserModal /> : null;
 */
export function useGate(options: {
  permissions?: Permission[];
  roles?: Role[];
}): { allowed: boolean; loading: boolean } {
  const { isLoading, hasPermission, hasAnyRole } = useAuth();
  const { permissions = [], roles = [] } = options;

  if (isLoading) return { allowed: false, loading: true };

  const permOk = permissions.length === 0 || hasPermission(...permissions);
  const roleOk = roles.length === 0 || hasAnyRole(...roles);

  return { allowed: permOk && roleOk, loading: false };
}
