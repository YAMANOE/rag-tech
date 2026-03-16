/**
 * api.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Axios instances and JWT interceptors for the Jordan National Policy
 * Intelligence Platform.
 *
 * Two instances are exported:
 *   • `authApi`  – unauthenticated (login / refresh / logout endpoints)
 *   • `apiClient` – authenticated; automatically attaches the Bearer token and
 *                   handles 401 → silent refresh → retry.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import axios, {
  type AxiosError,
  type AxiosInstance,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";
import Cookies from "js-cookie";

// ─── Base URL ─────────────────────────────────────────────────────────────────

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "/api/v1";

// ─── Unauthenticated client (auth routes only) ────────────────────────────────

export const authApi: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
  withCredentials: true, // send cookies on same-origin requests
});

// ─── Authenticated client ─────────────────────────────────────────────────────

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: { "Content-Type": "application/json" },
  withCredentials: true,
});

// ─── Request interceptor – attach Bearer token ────────────────────────────────

apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // Read token from module-level window property set by AuthContext
    const token =
      typeof window !== "undefined"
        ? (window as Window & { __jpip_token?: string | null }).__jpip_token
        : null;

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error: AxiosError) => Promise.reject(error)
);

// ─── Refresh-token state ──────────────────────────────────────────────────────

let isRefreshing = false;
// Queue of { resolve, reject } callbacks waiting for a fresh token
let failedQueue: Array<{
  resolve: (token: string) => void;
  reject: (err: unknown) => void;
}> = [];

function processQueue(error: unknown, token: string | null = null) {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token!);
    }
  });
  failedQueue = [];
}

// ─── Response interceptor – handle 401 → refresh → retry ─────────────────────

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as AxiosRequestConfig & {
      _retry?: boolean;
    };

    if (error.response?.status !== 401 || originalRequest._retry) {
      return Promise.reject(error);
    }

    if (isRefreshing) {
      // Another refresh is already in flight – queue this request
      return new Promise<string>((resolve, reject) => {
        failedQueue.push({ resolve, reject });
      }).then((token) => {
        if (originalRequest.headers) {
          (originalRequest.headers as Record<string, string>)[
            "Authorization"
          ] = `Bearer ${token}`;
        }
        return apiClient(originalRequest);
      });
    }

    originalRequest._retry = true;
    isRefreshing = true;

    const refreshToken = Cookies.get("jpip_rt");

    if (!refreshToken) {
      // No refresh token → force logout
      redirectToLogin();
      return Promise.reject(error);
    }

    try {
      const { data } = await authApi.post<{
        accessToken: string;
        refreshToken: string;
        expiresIn: number;
      }>("/auth/refresh", { refreshToken });

      // Update the in-memory token
      if (typeof window !== "undefined") {
        (window as Window & { __jpip_token?: string | null }).__jpip_token =
          data.accessToken;
      }
      Cookies.set("jpip_at", data.accessToken, {
        expires:  new Date(Date.now() + data.expiresIn * 1000),
        secure:   process.env.NODE_ENV === "production",
        sameSite: "strict",
      });
      Cookies.set("jpip_rt", data.refreshToken, {
        expires:  7,
        secure:   process.env.NODE_ENV === "production",
        sameSite: "strict",
      });

      processQueue(null, data.accessToken);

      if (originalRequest.headers) {
        (originalRequest.headers as Record<string, string>)[
          "Authorization"
        ] = `Bearer ${data.accessToken}`;
      }
      return apiClient(originalRequest);
    } catch (refreshError) {
      processQueue(refreshError, null);
      redirectToLogin();
      return Promise.reject(refreshError);
    } finally {
      isRefreshing = false;
    }
  }
);

// ─── Utility ──────────────────────────────────────────────────────────────────

function redirectToLogin() {
  if (typeof window !== "undefined") {
    window.location.replace("/login");
  }
}

// ─── Typed resource-specific fetchers ────────────────────────────────────────

export const api = {
  // Auth
  auth: {
    login:   (body: { email: string; password: string }) =>
      authApi.post("/auth/login", body),
    register: (body: { fullName: string; email: string; password: string }) =>
      authApi.post("/auth/register", body),
    logout:  () => authApi.post("/auth/logout"),
    refresh: (refreshToken: string) =>
      authApi.post("/auth/refresh", { refreshToken }),
    me:      () => apiClient.get("/auth/me"),
  },

  // Dashboard
  dashboard: {
    stats:       () => apiClient.get("/dashboard/stats"),
    recentAudits: (limit = 5) =>
      apiClient.get(`/dashboard/recent-audits?limit=${limit}`),
  },

  // Regulations
  regulations: {
    list:   (params?: Record<string, unknown>) =>
      apiClient.get("/regulations", { params }),
    getById:(id: string) => apiClient.get(`/regulations/${id}`),
    upload: (formData: FormData) =>
      apiClient.post("/regulations/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      }),
    delete: (id: string) => apiClient.delete(`/regulations/${id}`),
  },

  // Conflict discovery
  conflicts: {
    list:    (params?: Record<string, unknown>) =>
      apiClient.get("/conflicts", { params }),
    getById: (id: string) => apiClient.get(`/conflicts/${id}`),
    graph:   () => apiClient.get("/conflicts/graph"),
    resolve: (id: string, body: { resolution: string }) =>
      apiClient.patch(`/conflicts/${id}/resolve`, body),
  },

  // AI Assistant
  assistant: {
    chat: (body: { sessionId: string; message: string }) =>
      apiClient.post("/assistant/chat", body),
    sessions: () =>
      apiClient.get("/assistant/sessions"),
    createSession: (body?: { title?: string }) =>
      apiClient.post("/assistant/sessions", body ?? {}),
    deleteSession: (sessionId: string) =>
      apiClient.delete(`/assistant/sessions/${sessionId}`),
    history: (sessionId: string) =>
      apiClient.get(`/assistant/sessions/${sessionId}/messages`),
  },

  // Admin – Users
  adminUsers: {
    list:      (params?: Record<string, unknown>) =>
      apiClient.get("/admin/users", { params }),
    getById:   (id: string) => apiClient.get(`/admin/users/${id}`),
    create:    (body: { fullName: string; email: string; password: string; role: "admin" | "viewer" }) =>
      apiClient.post("/admin/users", body),
    update:    (id: string, body: { role: "viewer" | "admin" | "super_admin" }) =>
      apiClient.patch(`/admin/users/${id}`, body),
    delete: (id: string) =>
      apiClient.delete(`/admin/users/${id}`),
    assignRoles:(id: string, roleIds: string[]) =>
      apiClient.put(`/admin/users/${id}/roles`, { roleIds }),
  },

  // Admin – Roles
  adminRoles: {
    list:   () => apiClient.get("/admin/roles"),
    create: (body: Record<string, unknown>) =>
      apiClient.post("/admin/roles", body),
    update: (id: string, body: Record<string, unknown>) =>
      apiClient.patch(`/admin/roles/${id}`, body),
  },

  // Audit Logs
  auditLogs: {
    list: (params?: Record<string, unknown>) =>
      apiClient.get("/audit-logs", { params }),
  },
};
