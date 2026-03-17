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

const INITIAL_NOTIFICATIONS: AppNotification[] = [];

// ─── Internal state ───────────────────────────────────────────────────────────

// We store a reference-stable snapshot so useSyncExternalStore can detect
// changes by reference equality.
let _snapshot: AppNotification[] = [...INITIAL_NOTIFICATIONS];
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
    return INITIAL_NOTIFICATIONS;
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
