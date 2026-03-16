// ─── Auth & RBAC Types ────────────────────────────────────────────────────────

/**
 * Granular permission strings mirroring the PostgreSQL `permissions` table.
 * Format: <resource>.<sub-resource>.<action>
 */
export type Permission =
  // Legislation
  | "regulation.read"
  | "regulation.upload"
  | "regulation.delete"
  // AI Assistant
  | "assistant.use"
  // Admin – users
  | "admin.users.read"
  | "admin.users.write"
  | "admin.users.create"
  | "admin.users.delete"
  // Admin – roles
  | "admin.roles.read"
  | "admin.roles.write"
  // Audit logs
  | "audit.read";

export type Role = "super_admin" | "admin" | "viewer";

export interface CurrentUser {
  userId:      string;
  email:       string;
  fullName:    string;
  avatarUrl?:  string;
  roles:       Role[];
  permissions: Permission[];
  /** Preferred UI language: 'ar' (RTL) or 'en' (LTR) */
  preferredLang: "ar" | "en";
}

export interface AuthState {
  user:          CurrentUser | null;
  accessToken:   string | null;
  isLoading:     boolean;
  isAuthenticated: boolean;
}

export interface LoginCredentials {
  email:    string;
  password: string;
}

export interface AuthTokenResponse {
  accessToken:  string;
  refreshToken: string;
  expiresIn:    number;
  user:         CurrentUser;
}
