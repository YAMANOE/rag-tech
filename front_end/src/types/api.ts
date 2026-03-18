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
  docTypeKey?:  "law" | "regulation" | "instructions" | "agreement" | "other";
  docTypeLabel?: string;
  docNumber?:   string;
  issueYear?:   string;
  numberApplicable?: boolean;
  officialReference?: string;
  numberSource?: string;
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
  doc_type_key?: "law" | "regulation" | "instructions" | "agreement" | "other";
  doc_type_label?: string;
  doc_number: string;
  issue_year: string;
  number_applicable?: boolean;
  official_reference?: string;
  number_source?: string;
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
  userId:  string;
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

// ── V2 Legal Intelligence Types ──────────────────────────────────────────────

export interface AmendmentImpactResult {
  run_id: string;
  summary: Record<string, unknown>;
  impacts: Array<{
    target_doc_slug: string;
    impact_type: "direct" | "indirect" | "speculative";
    severity: "minor" | "major" | "critical";
    impact_score: number;
    confidence: number;
    reasoning_text: string;
    affected_sectors: string[];
    stakeholders: string[];
    review_recommendation: string;
  }>;
  metrics: Record<string, unknown>;
  confidence: Record<string, unknown>;
  explainability: ExplainabilityBlock;
}

export interface ExplainabilityBlock {
  trace_id: string;
  rules_applied: Array<{ rule: string }>;
  model_steps: unknown[];
  inference_vs_explicit: {
    explicit_text_evidence: boolean;
    machine_inference: boolean;
  };
}

export interface LawTimeline {
  doc_slug: string;
  title_ar: string;
  versions: Array<{
    version_id: string;
    version_label: string;
    effective_from: string;
    effective_to: string;
    is_current: boolean;
  }>;
  events: Array<{
    event_type: string;
    event_date: string;
    source_ref: string;
    payload: Record<string, unknown>;
  }>;
  explainability: ExplainabilityBlock;
}

export interface ObligationRecord {
  obligation_id: string;
  doc_slug: string;
  section_id: string;
  obligation_text: string;
  obligated_party: string | null;
  deadline_text: string | null;
  penalty_text: string | null;
  regulator_text: string | null;
  required_documents: string[];
  sector: string | null;
  confidence: number;
  status: "draft" | "published" | "review_required" | "overridden";
}

export interface ConflictV2Record {
  conflict_id: string;
  source_conflict_key: string;
  conflict_taxonomy: string;
  severity: "minor" | "major" | "critical";
  confidence: number;
  source_doc_slug: string;
  target_doc_slug: string | null;
  explanation_summary: string;
  resolution_principle: string;
}

export interface DraftReviewResult {
  run_id: string;
  quality_score: number;
  findings: Array<{
    finding_category: string;
    severity: "minor" | "major" | "critical";
    finding_text: string;
    recommendation: string | null;
  }>;
  evidence: Array<Record<string, unknown>>;
  confidence: Record<string, unknown>;
  explainability: ExplainabilityBlock;
}

export interface SimulationResult {
  run_id: string;
  summary: Record<string, unknown>;
  findings: Array<{
    finding_category: string;
    severity: "minor" | "major" | "critical";
    finding_text: string;
    affected_doc_slug: string | null;
  }>;
  recommendations: Array<{
    recommendation_type: string;
    recommendation_text: string;
    priority: number;
  }>;
  confidence: Record<string, unknown>;
  explainability: ExplainabilityBlock;
}
