/**
 * mock-data.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Realistic mock data that mirrors the PostgreSQL authz / audit-log schema.
 * Replace each export with a real `apiClient` call to go production-ready.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import type {
  AuditLog,
  AdminUser,
  ConflictGraph,
  DashboardStats,
  LegalConflict,
  Regulation,
} from "@/types/api";
import type { CurrentUser } from "@/types/auth";

// ─── Dashboard ────────────────────────────────────────────────────────────────

export const mockDashboardStats: DashboardStats = {
  totalRegulations:  347,
  activeConflicts:    23,
  resolvedConflicts: 112,
  recentAuditCount:  85,
  lastSyncedAt:      "2026-03-12T08:30:00Z",
};

// ─── Regulations ──────────────────────────────────────────────────────────────

export const mockRegulations: Regulation[] = [
  {
    id:            "reg-001",
    titleAr:       "قانون العمل الأردني",
    titleEn:       "Jordanian Labour Law",
    status:        "active",
    category:      "Labour",
    publishedAt:   "2023-01-15",
    conflictCount:  3,
  },
  {
    id:            "reg-002",
    titleAr:       "قانون ضريبة الدخل",
    titleEn:       "Income Tax Law No. 34 of 2014",
    status:        "active",
    category:      "Taxation",
    publishedAt:   "2014-07-01",
    conflictCount:  7,
  },
  {
    id:            "reg-003",
    titleAr:       "قانون حماية المستهلك",
    titleEn:       "Consumer Protection Law",
    status:        "active",
    category:      "Commerce",
    publishedAt:   "2017-03-10",
    conflictCount:  1,
  },
  {
    id:            "reg-004",
    titleAr:       "قانون الاتصالات",
    titleEn:       "Telecommunications Law",
    status:        "superseded",
    category:      "Technology",
    publishedAt:   "2009-06-22",
    conflictCount:  0,
  },
  {
    id:            "reg-005",
    titleAr:       "نظام حماية البيانات الشخصية",
    titleEn:       "Personal Data Protection Regulation",
    status:        "draft",
    category:      "Cybersecurity",
    publishedAt:   "2025-11-01",
    conflictCount:  2,
  },
];

// ─── Legal Conflicts ──────────────────────────────────────────────────────────

export const mockConflicts: LegalConflict[] = [
  {
    id:         "conflict-001",
    type:       "contradictory_relation_pair",
    severity:   "critical",
    score:      87,
    status:     "open",
    detectedAt: "2026-02-20T10:15:00Z",
    source:     { docId: "reg-001", docSlug: "law-labour", titleAr: "قانون العمل الأردني" },
    target:     { docId: "reg-002", docSlug: "law-income-tax", titleAr: "قانون ضريبة الدخل" },
    summary:
      "Article 14(3) of the Labour Law mandates employer tax withholding obligations that directly contradict the independent-contractor exemptions in Income Tax Law Article 22.",
    evidence:   [{ kind: "edge", edgeType: "REFERS_TO" }],
  },
  {
    id:         "conflict-002",
    type:       "supersession_overlap",
    severity:   "major",
    score:      61,
    status:     "reviewed",
    detectedAt: "2026-03-01T14:00:00Z",
    source:     { docId: "reg-003", docSlug: "law-consumer-protection", titleAr: "قانون حماية المستهلك" },
    target:     { docId: "reg-005", docSlug: "reg-data-protection", titleAr: "نظام حماية البيانات الشخصية" },
    summary:
      "Conflicting data retention periods: Consumer Protection Law requires 5-year records while the draft Data Protection Regulation limits retention to 2 years without explicit consent.",
    evidence:   [{ kind: "edge", edgeType: "SUPERSEDES" }],
  },
  {
    id:         "conflict-003",
    type:       "duplicate_identity",
    severity:   "minor",
    score:      32,
    status:     "resolved",
    detectedAt: "2025-12-10T09:00:00Z",
    source:     { docId: "reg-001", docSlug: "law-labour", titleAr: "قانون العمل الأردني" },
    target:     { docId: "reg-003", docSlug: "law-consumer-protection", titleAr: "قانون حماية المستهلك" },
    summary:
      "Minor definitional overlap on 'service provider' across both laws causing ambiguous business-registration requirements.",
    evidence:   [{ kind: "identity", field: "doc_number" }],
  },
];

// ─── Conflict Graph ───────────────────────────────────────────────────────────

export const mockConflictGraph: ConflictGraph = {
  nodes: [
    { id: "reg-001", label: "Labour Law",       type: "regulation", val: 8,  color: "#1d4ed8" },
    { id: "reg-002", label: "Income Tax Law",   type: "regulation", val: 10, color: "#1d4ed8" },
    { id: "reg-003", label: "Consumer Protect.",type: "regulation", val: 6,  color: "#1d4ed8" },
    { id: "reg-004", label: "Telecom Law",      type: "regulation", val: 4,  color: "#94a3b8" },
    { id: "reg-005", label: "Data Protection",  type: "regulation", val: 7,  color: "#1d4ed8" },
  ],
  links: [
    { source: "reg-001", target: "reg-002", severity: "critical", label: "Tax withholding conflict" },
    { source: "reg-003", target: "reg-005", severity: "major",    label: "Retention period mismatch" },
    { source: "reg-001", target: "reg-003", severity: "minor",    label: "Definitional overlap" },
  ],
};

// ─── Admin Users (mirrors authz.users + authz.user_roles) ────────────────────

export const mockAdminUsers: AdminUser[] = [
  {
    userId:    "usr-0001",
    email:     "ahmad.analyst@mot.gov.jo",
    fullName:  "Ahmad Al-Qalalwah",
    roles:     ["policy_analyst"],
    isActive:  true,
    createdAt: "2025-06-01T00:00:00Z",
    lastLogin: "2026-03-12T07:45:00Z",
  },
  {
    userId:    "usr-0002",
    email:     "layla.reviewer@mot.gov.jo",
    fullName:  "Layla Hassan",
    roles:     ["legal_reviewer"],
    isActive:  true,
    createdAt: "2025-08-15T00:00:00Z",
    lastLogin: "2026-03-11T18:30:00Z",
  },
  {
    userId:    "usr-0003",
    email:     "omar.admin@mot.gov.jo",
    fullName:  "Omar Zaid",
    roles:     ["super_admin"],
    isActive:  true,
    createdAt: "2025-01-01T00:00:00Z",
    lastLogin: "2026-03-12T08:01:00Z",
  },
  {
    userId:    "usr-0004",
    email:     "reem.viewer@mot.gov.jo",
    fullName:  "Reem Al-Farsi",
    roles:     ["viewer"],
    isActive:  false,
    createdAt: "2025-10-20T00:00:00Z",
    lastLogin: null,
  },
];

// ─── Audit Logs (mirrors audit.audit_logs) ────────────────────────────────────

export const mockAuditLogs: AuditLog[] = [
  {
    id:           "aud-001",
    actorEmail:   "omar.admin@mot.gov.jo",
    actionCode:   "USER_ROLE_ASSIGNED",
    resourceType: "user",
    resourceId:   "usr-0001",
    ipAddress:    "10.0.0.5",
    outcome:      "success",
    metadata:     { assignedRole: "policy_analyst" },
    createdAt:    "2026-03-12T08:05:00Z",
  },
  {
    id:           "aud-002",
    actorEmail:   "ahmad.analyst@mot.gov.jo",
    actionCode:   "REGULATION_UPLOAD",
    resourceType: "regulation",
    resourceId:   "reg-005",
    ipAddress:    "10.0.0.22",
    outcome:      "success",
    metadata:     { filename: "data-protection-draft.pdf", sizeKb: 2048 },
    createdAt:    "2026-03-11T15:22:00Z",
  },
  {
    id:           "aud-003",
    actorEmail:   "layla.reviewer@mot.gov.jo",
    actionCode:   "CONFLICT_RESOLVE",
    resourceType: "conflict",
    resourceId:   "conflict-003",
    ipAddress:    "10.0.0.31",
    outcome:      "success",
    metadata:     { resolution: "Definitional clarification added via amendment." },
    createdAt:    "2026-03-10T11:50:00Z",
  },
  {
    id:           "aud-004",
    actorEmail:   "unknown@external.io",
    actionCode:   "LOGIN_ATTEMPT",
    resourceType: "auth",
    resourceId:   null,
    ipAddress:    "192.168.1.200",
    outcome:      "failure",
    metadata:     { reason: "Invalid credentials" },
    createdAt:    "2026-03-09T03:14:00Z",
  },
  {
    id:           "aud-005",
    actorEmail:   "ahmad.analyst@mot.gov.jo",
    actionCode:   "ASSISTANT_QUERY",
    resourceType: "assistant",
    resourceId:   null,
    ipAddress:    "10.0.0.22",
    outcome:      "success",
    metadata:     { queryLength: 124, docsReferenced: 3 },
    createdAt:    "2026-03-08T10:00:00Z",
  },
];

// ─── Mock current user (dev / Storybook) ──────────────────────────────────────

// ─── Mutable mock counters ──────────────────────────────────────────────────
// These let upload/delete actions in the UI reflect realistically in stats
// across page navigations without a real API.

let _totalLegislations = 6412;

/** Returns the current mock total legislation count. */
export function getMockTotalLegislations(): number {
  return _totalLegislations;
}

/** Call after a successful upload to bump the mock total by one. */
export function incrementMockLegislations(): void {
  _totalLegislations++;
}

// ─── Mock current user (dev / Storybook) ──────────────────────────────────────

// ─── Mock users (dev / Storybook) ───────────────────────────────────────────────
// Switch mockCurrentUser to any of the three to test each portal.

/** SUPER ADMIN — sees all links including Admin Management */
export const mockSuperAdmin: CurrentUser = {
  userId:        "usr-0000",
  email:         "super@mot.gov.jo",
  fullName:      "Nour Al-Rashid",
  roles:         ["super_admin"],
  permissions:   [
    "regulation.read",
    "regulation.upload",
    "assistant.query",
    "audit.read",
    "conflict.read",
    "user.read",
    "user.write",
  ],
  preferredLang: "ar",
};

/** ADMIN — sees Legislation, Upload, AI Assistant, Audit Logs */
export const mockAdmin: CurrentUser = {
  userId:        "usr-0001",
  email:         "ahmad.analyst@mot.gov.jo",
  fullName:      "Ahmad Al-Qalalwah",
  roles:         ["admin"],
  permissions:   [
    "regulation.read",
    "regulation.upload",
    "assistant.query",
    "audit.read",
    "conflict.read",
    "user.read",
  ],
  preferredLang: "ar",
};

/** VIEWER — sees only Legislation and AI Assistant */
export const mockViewer: CurrentUser = {
  userId:        "usr-0002",
  email:         "viewer@mot.gov.jo",
  fullName:      "Sara Al-Khalidi",
  roles:         ["viewer"],
  permissions:   [
    "regulation.read",
    "assistant.query",
    "conflict.read",
  ],
  preferredLang: "ar",
};

// Active session user — swap to mockSuperAdmin or mockViewer to test portals
export const mockCurrentUser: CurrentUser = mockAdmin;
