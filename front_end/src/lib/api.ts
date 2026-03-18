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
import type { ChatStreamEvent } from "@/types/api";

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

    try {
      const { data } = await authApi.post<{
        accessToken: string;
        expiresIn: number;
      }>("/auth/refresh");

      // Update the in-memory token
      if (typeof window !== "undefined") {
        (window as Window & { __jpip_token?: string | null }).__jpip_token =
          data.accessToken;
      }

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
    refresh: () => authApi.post("/auth/refresh"),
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

  // Legislation search/lookup
  legislation: {
    list: () =>
      apiClient.get("/legislation"),
    detail: (docSlug: string) =>
      apiClient.get(`/legislation/${encodeURIComponent(docSlug)}`),
    search: (query: string, limit = 20) =>
      apiClient.get("/legislation/search", { params: { q: query, limit } }),
    searchSections: (query: string, limit = 20, docSlug?: string) =>
      apiClient.get("/legislation/sections/search", { params: { q: query, limit, doc_slug: docSlug } }),
    relations: (docSlug: string) =>
      apiClient.get(`/legislation/${encodeURIComponent(docSlug)}/relations`),
  },

  // Conflict discovery
  conflicts: {
    list:    (params?: Record<string, unknown>) =>
      apiClient.get("/conflicts", { params }),
    getById: (id: string) => apiClient.get(`/conflicts/${id}`),
    graph:   () => apiClient.get("/conflicts/graph"),
    rebuild: () => apiClient.post("/conflicts/rebuild"),
    resolve: (id: string, body: { resolution: string }) =>
      apiClient.patch(`/conflicts/${id}/resolve`, body),
  },

  // AI Assistant
  assistant: {
    chat: (body: { sessionId: string; message: string }) =>
      apiClient.post("/assistant/chat", body),
    stream: async (body: { sessionId: string; message: string }) => {
      const token =
        typeof window !== "undefined"
          ? (window as Window & { __jpip_token?: string | null }).__jpip_token
          : null;

      const response = await fetch(`${API_BASE_URL}/assistant/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        credentials: "include",
        body: JSON.stringify(body),
      });

      if (!response.ok || !response.body) {
        throw new Error(`Stream request failed with status ${response.status}`);
      }
      return response;
    },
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

// ─── V2 Legal Intelligence API ────────────────────────────────────────────────

const V2_BASE = process.env.NEXT_PUBLIC_API_URL
  ? process.env.NEXT_PUBLIC_API_URL.replace(/\/api\/v1\/?$/, "/api/v2")
  : "/api/v2";

const v2Client: AxiosInstance = axios.create({
  baseURL: V2_BASE,
  timeout: 60_000,
  headers: { "Content-Type": "application/json" },
  withCredentials: true,
});

v2Client.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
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

export const v2Api = {
  amendmentImpact: {
    analyze: (body: { source_doc_slug: string; proposed_change?: string; as_of_date?: string; max_depth?: number; include_speculative?: boolean }) =>
      v2Client.post("/amendment-impact/analyze", body),
    getRun: (runId: string) =>
      v2Client.get(`/amendment-impact/runs/${runId}`),
    getLawHistory: (docSlug: string, limit = 25) =>
      v2Client.get(`/amendment-impact/laws/${docSlug}?limit=${limit}`),
  },

  timeMachine: {
    timeline: (docSlug: string) =>
      v2Client.get(`/time-machine/laws/${docSlug}`),
    search: (query: string, limit = 20) =>
      v2Client.get("/time-machine/search", { params: { q: query, limit } }),
    asOf: (params: { doc_slug: string; as_of_date: string }) =>
      v2Client.get("/time-machine/as-of", { params }),
    diff: (params: { doc_slug: string; from_version: string; to_version: string; context_lines?: number }) =>
      v2Client.get("/time-machine/diff", { params }),
  },

  obligations: {
    extract: (body: { doc_slug?: string; max_documents?: number; persist?: boolean }) =>
      v2Client.post("/obligations/extract", body),
    list: (params?: Record<string, unknown>) =>
      v2Client.get("/obligations", { params }),
    review: (obligationId: string, body: { decision: string; notes?: string; overrides?: Record<string, unknown> }) =>
      v2Client.post(`/obligations/${obligationId}/review`, body),
  },

  conflicts: {
    analyze: (body?: { doc_slug_a?: string; doc_slug_b?: string }) =>
      v2Client.post("/conflicts/analyze", body ?? {}),
    list: (params?: Record<string, unknown>) =>
      v2Client.get("/conflicts", { params }),
    explain: (conflictId: string) =>
      v2Client.get(`/conflicts/${conflictId}/explain`),
  },

  drafting: {
    review: (body: { draft_text: string; title?: string; context_doc_slug?: string }) =>
      v2Client.post("/drafting/review", body),
  },

  simulations: {
    whatIf: (body: { proposal_text: string; mode?: string; target_doc_slug?: string; include_speculative?: boolean }) =>
      v2Client.post("/simulations/what-if", body),
  },
};


export async function* readNdjsonStream(response: Response): AsyncGenerator<ChatStreamEvent, void, void> {
  const reader = response.body?.getReader();
  if (!reader) return;

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      yield JSON.parse(trimmed) as ChatStreamEvent;
    }
  }

  if (buffer.trim()) {
    yield JSON.parse(buffer.trim()) as ChatStreamEvent;
  }
}
