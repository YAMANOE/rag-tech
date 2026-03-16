/**
 * notificationStore.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Lightweight singleton store for live notifications.
 * Uses a module-level array + subscriber pattern so any component can:
 *   - push a new notification  →  notificationStore.push(item)
 *   - subscribe to changes     →  notificationStore.subscribe(fn)
 *
 * No external dependencies; works with React via `useSyncExternalStore`.
 * ─────────────────────────────────────────────────────────────────────────────
 */

export type NotificationSeverity = "conflict_alert" | "success" | "info";

export interface AppNotification {
  id:        string;
  titleAr:   string;
  titleEn:   string;
  bodyAr:    string;
  bodyEn:    string;
  severity:  NotificationSeverity;
  read:      boolean;
  timestamp: string; // ISO string
}

// ─── Seed data (the existing mock items, now typed properly) ──────────────────

const SEED: AppNotification[] = [
  {
    id:        "n3",
    titleAr:   "تم حل التعارض رقم 003",
    titleEn:   "Conflict #003 resolved",
    bodyAr:    "بواسطة: layla.reviewer@mot.gov.jo",
    bodyEn:    "By: layla.reviewer@mot.gov.jo",
    severity:  "info",
    read:      true,
    timestamp: new Date(Date.now() - 86_400_000).toISOString(), // yesterday
  },
  {
    id:        "n2",
    titleAr:   "اكتملت عملية رفع اللائحة",
    titleEn:   "Regulation upload complete",
    bodyAr:    "تمت معالجة ملف data-protection-draft.pdf",
    bodyEn:    "data-protection-draft.pdf processed",
    severity:  "info",
    read:      false,
    timestamp: new Date(Date.now() - 3_600_000).toISOString(), // 1 hr ago
  },
  {
    id:        "n1",
    titleAr:   "تم اكتشاف تعارض جديد",
    titleEn:   "New conflict detected",
    bodyAr:    "قانون العمل ↔ قانون ضريبة الدخل",
    bodyEn:    "Labour Law ↔ Income Tax Law",
    severity:  "conflict_alert",
    read:      false,
    timestamp: new Date(Date.now() - 120_000).toISOString(),   // 2 min ago
  },
];

// ─── Internal state ───────────────────────────────────────────────────────────

// We store a reference-stable snapshot so useSyncExternalStore can detect
// changes by reference equality.
let _snapshot: AppNotification[] = [...SEED];
const _subscribers = new Set<() => void>();

function _notify() {
  _snapshot = [..._snapshot]; // new reference → triggers re-render
  _subscribers.forEach((fn) => fn());
}

// ─── Public API ───────────────────────────────────────────────────────────────

export const notificationStore = {
  /** Subscribe to store changes. Returns an unsubscribe function. */
  subscribe(fn: () => void): () => void {
    _subscribers.add(fn);
    return () => _subscribers.delete(fn);
  },

  /** Returns the current snapshot (stable reference between mutations). */
  getSnapshot(): AppNotification[] {
    return _snapshot;
  },

  /** Server snapshot for SSR (empty — notifications are client-only). */
  getServerSnapshot(): AppNotification[] {
    return SEED;
  },

  /** Push a new notification to the top of the list. */
  push(item: Omit<AppNotification, "id" | "read">): void {
    const fresh: AppNotification = {
      ...item,
      id:   `ntf-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      read: false,
    };
    _snapshot = [fresh, ..._snapshot];
    _subscribers.forEach((fn) => fn());
  },

  /** Mark a single notification as read. */
  markRead(id: string): void {
    _snapshot = _snapshot.map((n) => (n.id === id ? { ...n, read: true } : n));
    _notify();
  },

  /** Mark ALL notifications as read. */
  markAllRead(): void {
    _snapshot = _snapshot.map((n) => ({ ...n, read: true }));
    _notify();
  },
};
