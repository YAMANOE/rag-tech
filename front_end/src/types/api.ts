// ─── Shared API / Domain Types ────────────────────────────────────────────────

export interface ApiResponse<T> {
  data:    T;
  message: string;
  success: boolean;
}

export interface PaginatedResponse<T> {
  items:      T[];
  total:      number;
  page:       number;
  pageSize:   number;
  totalPages: number;
}

// ── Regulation / Legislation ──────────────────────────────────────────────────
export interface Regulation {
  id:           string;
  docSlug?:     string;
  titleAr:      string;
  titleEn:      string;
  status:       "active" | "superseded" | "draft" | "repealed";
  category:     string;
  publishedAt:  string; // ISO date
  sourceUrl?:   string;
  conflictCount: number;
}

// ── Conflict ──────────────────────────────────────────────────────────────────
export interface LegalConflict {
  id:           string;
  type:         string;
  severity:     "critical" | "major" | "minor";
  score:        number;
  status:       "open" | "reviewed" | "resolved" | "ignored";
  detectedAt:   string;
  source: {
    docId: string;
    docSlug: string;
    titleAr?: string | null;
  };
  target?: {
    docId: string;
    docSlug: string;
    titleAr?: string | null;
  } | null;
  summary:      string;
  evidence:     Array<Record<string, unknown>>;
}

// ── Chat / AI Assistant ───────────────────────────────────────────────────────
export interface ChatMessage {
  id:        string;
  role:      "user" | "assistant";
  content:   string;
  timestamp: string;
  references?: ReferenceDoc[];
}

export interface ReferenceDoc {
  id:       string;
  titleAr:  string;
  titleEn:  string;
  excerpt:  string;
  url?:     string;
}

// ── Admin – Users ─────────────────────────────────────────────────────────────
export interface AdminUser {
  userId:    string;
  email:     string;
  fullName:  string;
  roles:     string[];
  isActive:  boolean;
  createdAt: string;
  lastLogin: string | null;
}

// ── Audit Log ─────────────────────────────────────────────────────────────────
export interface AuditLog {
  id:          string;
  actorEmail:  string;
  actionCode:  string;
  resourceType: string;
  resourceId:  string | null;
  ipAddress:   string;
  outcome:     "success" | "failure";
  metadata:    Record<string, unknown>;
  createdAt:   string;
}

// ── Dashboard Stats ───────────────────────────────────────────────────────────
export interface DashboardStats {
  totalRegulations:   number;
  activeConflicts:    number;
  resolvedConflicts:  number;
  recentAuditCount:   number;
  lastSyncedAt:       string;
}

// ── Graph Visualization ───────────────────────────────────────────────────────
export interface GraphNode {
  id:    string;
  label: string;
  type:  "regulation" | "conflict";
  val?:  number;
  color?: string;
}

export interface GraphLink {
  source:   string;
  target:   string;
  severity: "critical" | "major" | "minor";
  label?:   string;
}

export interface ConflictGraph {
  nodes: GraphNode[];
  links: GraphLink[];
}
