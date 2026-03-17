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

export interface LegislationSection {
  section_id: string;
  section_label: string;
  raw_text: string;
  normalized_text: string;
  section_type: string;
  section_number: string;
  parent_section_id: string;
  display_order: string;
  version_id: string;
}

export interface LegislationDocumentDetail {
  doc_slug: string;
  doc_id: string;
  title_ar: string;
  title_en: string;
  doc_type: string;
  doc_number: string;
  issue_year: string;
  publication_date: string;
  effective_date: string;
  status_normalized: string;
  primary_topic_ar: string;
  sections: LegislationSection[];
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
export interface SuggestionItem {
  id: string;
  kind: "follow_up" | "summary" | "full_text" | "conflict_check";
  label: string;
  prompt: string;
  doc_slug?: string | null;
  title_ar?: string | null;
}

export interface ChatMessage {
  id:        string;
  role:      "user" | "assistant";
  content:   string;
  timestamp: string;
  references?: ReferenceDoc[];
  suggestions?: SuggestionItem[];
}

export interface ReferenceDoc {
  id:       string;
  titleAr:  string;
  titleEn:  string;
  excerpt:  string;
  url?:     string;
  docSlug?: string;
  sectionLabel?: string;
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
  totalUsers:         number;
  activeUsers:        number;
  activeSessions:     number;
  activeConflicts:    number;
  resolvedConflicts:  number;
  recentAuditCount:   number;
  averageAssistantLatencyMs: number;
  lastSyncedAt:       string;
}

export interface DashboardAnalytics {
  overview: {
    totalRegulations: number;
    totalUsers: number;
    activeUsers: number;
    activeSessions: number;
    openConflicts: number;
    resolvedConflicts: number;
    recentAuditCount: number;
    averageAssistantLatencyMs: number;
    lastSyncedAt: string;
  };
  indexing: {
    totalPassages: number;
    embeddedPassages: number;
    pendingJobs: number;
    failedJobs: number;
    coveragePercent: number;
    latestIngestionRun: {
      runId: string;
      dataset: string;
      status: string;
      filesProcessed: number;
      documentsProcessed: number;
      sectionsProcessed: number;
      passagesCreated: number;
      jobsEnqueued: number;
      startedAt: string | null;
      finishedAt: string | null;
    } | null;
  };
  roleBreakdown: Array<{ role: string; total: number }>;
  conflictsBySeverity: Array<{ severity: string; total: number }>;
  assistantQueriesByDay: Array<{ day: string; total: number }>;
  auditVolumeByDay: Array<{ day: string; total: number }>;
  topConflictDocuments: Array<{
    docSlug: string;
    titleAr: string;
    conflictCount: number;
    rawConflictCount: number;
  }>;
}

export type ChatStreamEvent =
  | { type: "status"; stage: string; message?: string; intent?: string; domainScore?: number }
  | { type: "delta"; delta: string }
  | {
      type: "done";
      reply: string;
      sources: string[];
      suggestions: SuggestionItem[];
      retrievedContext: Array<Record<string, unknown>>;
      guardrails: Record<string, unknown>;
      memoryUpdate: Record<string, unknown>;
      latencyMs: number;
    }
  | {
      type: "persisted";
      sessionTitle: string;
      userMessage: ChatMessage;
      assistantMessage: ChatMessage;
      suggestions: SuggestionItem[];
      guardrails: Record<string, unknown>;
      latencyMs: number;
    }
  | { type: "error"; message: string };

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
