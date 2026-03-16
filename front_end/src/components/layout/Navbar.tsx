"use client";

/**
 * Navbar.tsx
 * ─────────────────────────────────────────────────────────────────────────────
 * Top navigation bar: user profile, language toggle, and notifications.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { useState, useSyncExternalStore } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import {
  Bell,
  Languages,
  LogOut,
  User,
  ChevronDown,
  CheckCircle2,
  AlertTriangle,
  Info,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/AuthContext";
import { notificationStore } from "@/lib/notificationStore";
import type { AppNotification } from "@/lib/notificationStore";
import type { Role } from "@/types/auth";

// ─── Role badge metadata ──────────────────────────────────────────────────

const ROLE_META: Record<Role, { labelAr: string; labelEn: string; cls: string }> = {
  super_admin: { labelAr: "مسؤول نظام خارق", labelEn: "Super Admin",      cls: "bg-indigo-900 text-indigo-100" },
  admin:       { labelAr: "مسؤول نظام",       labelEn: "System Admin",   cls: "bg-brand-700 text-white" },
  viewer:      { labelAr: "مشاهد / محلل",     labelEn: "Viewer / Analyst", cls: "bg-slate-100 text-slate-600" },
};

function RoleBadge({
  role,
  isRtl,
  size = "sm",
}: {
  role:   Role;
  isRtl:  boolean;
  size?:  "sm" | "md";
}) {
  const meta = ROLE_META[role] ?? ROLE_META.viewer;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full font-semibold",
        size === "sm" ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-xs",
        meta.cls,
      )}
    >
      {isRtl ? meta.labelAr : meta.labelEn}
    </span>
  );
}

// ─── Relative-time helper ─────────────────────────────────────────────────────

function relativeTime(iso: string, isRtl: boolean): string {
  const diffMs  = Date.now() - new Date(iso).getTime();
  const diffMin = Math.floor(diffMs / 60_000);
  if (diffMin < 1)  return isRtl ? "الآن" : "Just now";
  if (diffMin < 60) return isRtl ? `منذ ${diffMin} دقيقة` : `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr  < 24) return isRtl ? `منذ ${diffHr} ساعة` : `${diffHr}h ago`;
  return isRtl ? "أمس" : "Yesterday";
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function Navbar() {
  const router = useRouter();
  const { user, logout, toggleLanguage } = useAuth();
  const isRtl = user?.preferredLang === "ar";

  const notifications = useSyncExternalStore(
    notificationStore.subscribe,
    notificationStore.getSnapshot,
    notificationStore.getServerSnapshot,
  );

  const [profileOpen,      setProfileOpen]      = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const unreadCount = notifications.filter((n) => !n.read).length;
  const hasConflictUnread = notifications.some(
    (n) => !n.read && n.severity === "conflict_alert",
  );

  return (
    <header
      className={cn(
        "flex h-16 shrink-0 items-center justify-between",
        "border-b border-border bg-surface px-4 shadow-sm"
      )}
    >
      {/* ── Page title slot ────────────────────────────────────────────── */}
      <div className="flex items-center gap-2.5">
        {/* Petite seven-pointed star accent */}
        <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0 text-brand-700" fill="currentColor" aria-hidden="true">
          <polygon points="12,2 13.74,8.4 19.82,5.77 15.9,11.11 21.75,14.22 15.13,14.49 16.34,21.01 12,16 7.66,21.01 8.87,14.49 2.25,14.22 8.1,11.11 4.18,5.77 10.26,8.4" />
        </svg>
        <span className="font-arabic text-base font-bold text-brand-700">
          الْأُنْس
        </span>
        <span className="hidden rounded bg-petra-100 px-2 py-0.5 text-xs font-medium text-petra-700 sm:block">
          {isRtl ? "منصة التشريعات" : "Legislation Platform"}
        </span>
      </div>

      {/* ── Right actions ─────────────────────────────────────────────────── */}
      <div className="flex items-center gap-2">

        {/* Language toggle */}
        <button
          onClick={toggleLanguage}
          title={isRtl ? "Switch to English" : "التبديل إلى العربية"}
          className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-surface-subtle transition-colors"
        >
          <Languages className="h-4 w-4" />
          {isRtl ? "EN" : "عربي"}
        </button>

        {/* Notifications */}
        <div className="relative">
          <button
            onClick={() => {
              setNotificationsOpen((v) => !v);
              setProfileOpen(false);
            }}
            aria-label={`Notifications (${unreadCount} unread)`}
            className="relative flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-surface-subtle transition-colors"
          >
            <Bell
              className={cn(
                "h-5 w-5 transition-colors",
                hasConflictUnread ? "text-brand-700" : "text-slate-600",
              )}
            />
            {unreadCount > 0 && (
              <span className={cn(
                "absolute end-1.5 top-1.5 flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-bold text-white",
                hasConflictUnread ? "bg-brand-700" : "bg-slate-500",
              )}>
                {unreadCount}
              </span>
            )}
          </button>

          {notificationsOpen && (
            <NotificationPanel
              notifications={notifications}
              isRtl={isRtl}
              onClose={() => setNotificationsOpen(false)}
            />
          )}
        </div>

        {/* User profile */}
        <div className="relative">
          <button
            onClick={() => {
              setProfileOpen((v) => !v);
              setNotificationsOpen(false);
            }}
            className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-slate-700 hover:bg-surface-subtle transition-colors"
          >
            <UserAvatar user={user} />
            <div className="hidden flex-col items-start gap-0.5 sm:flex">
              <span className="text-xs font-semibold leading-tight text-slate-800">
                {user?.fullName ?? "User"}
              </span>
              {user?.roles?.[0] && (
                <RoleBadge role={user.roles[0]} isRtl={isRtl} size="sm" />
              )}
            </div>
            <ChevronDown className="h-3 w-3 text-slate-400" />
          </button>

          {profileOpen && (
            <ProfileDropdown
              user={user}
              isRtl={isRtl}
              onLogout={logout}
              onProfile={() => {
                router.push("/profile");
                setProfileOpen(false);
              }}
              onClose={() => setProfileOpen(false)}
            />
          )}
        </div>
      </div>
    </header>
  );
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function UserAvatar({ user }: { user: ReturnType<typeof useAuth>["user"] }) {
  if (user?.avatarUrl) {
    return (
      <Image
        src={user.avatarUrl}
        alt={user.fullName}
        width={32}
        height={32}
        className="h-8 w-8 rounded-full object-cover"
      />
    );
  }
  // Initials fallback
  const initials = (user?.fullName ?? "U")
    .split(" ")
    .map((n) => n[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-700 text-xs font-bold text-white">
      {initials}
    </span>
  );
}

function ProfileDropdown({
  user,
  isRtl,
  onLogout,
  onProfile,
  onClose,
}: {
  user:     ReturnType<typeof useAuth>["user"];
  isRtl:   boolean;
  onLogout: () => void;
  onProfile: () => void;
  onClose:  () => void;
}) {
  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 z-10" onClick={onClose} />
      <div
        className="absolute end-0 top-full z-20 mt-1 w-64 rounded-xl border border-border bg-surface shadow-card"
      >
        {/* ── User profile header ── */}
        <div className="border-b border-border px-4 py-3">
          <p className="text-sm font-semibold text-slate-800">{user?.fullName}</p>
          <p className="mt-0.5 truncate text-xs font-medium text-brand-700">{user?.email}</p>
          {user?.roles?.[0] && (
            <div className="mt-2">
              <RoleBadge role={user.roles[0]} isRtl={isRtl} size="md" />
            </div>
          )}
        </div>
        <ul className="py-1">
          <li>
            <button
              className="flex w-full items-center gap-2 ps-4 pe-3 py-2 text-sm text-slate-600 hover:bg-surface-subtle"
              onClick={onProfile}
            >
              <User className="h-4 w-4" />
              {isRtl ? "الملف الشخصي" : "My Profile"}
            </button>
          </li>
          <li>
            <button
              onClick={onLogout}
              className="flex w-full items-center gap-2 ps-4 pe-3 py-2 text-sm text-red-600 hover:bg-red-50"
            >
              <LogOut className="h-4 w-4" />
              {isRtl ? "تسجيل الخروج" : "Sign Out"}
            </button>
          </li>
        </ul>
      </div>
    </>
  );
}

function NotificationPanel({
  notifications,
  isRtl,
  onClose,
}: {
  notifications: AppNotification[];
  isRtl:         boolean;
  onClose:       () => void;
}) {
  const unread = notifications.filter((n) => !n.read).length;
  return (
    <>
      <div className="fixed inset-0 z-10" onClick={onClose} />
      <div className="absolute end-0 top-full z-20 mt-1 w-80 rounded-xl border border-border bg-surface shadow-card">

        {/* ── Header ── */}
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <p className="text-sm font-semibold text-slate-800">
              {isRtl ? "الإشعارات" : "Notifications"}
            </p>
            {unread > 0 && (
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-brand-700 text-[10px] font-bold text-white">
                {unread}
              </span>
            )}
          </div>
          {unread > 0 && (
            <button
              onClick={() => notificationStore.markAllRead()}
              className="text-[11px] font-medium text-brand-700 hover:underline"
            >
              {isRtl ? "تحديد الكل مقروءاً" : "Mark all read"}
            </button>
          )}
        </div>

        {/* ── List ── */}
        <ul className="max-h-80 divide-y divide-border overflow-y-auto">
          {notifications.length === 0 && (
            <li className="px-4 py-8 text-center text-xs text-slate-400">
              {isRtl ? "لا توجد إشعارات" : "No notifications"}
            </li>
          )}
          {notifications.map((n) => (
            <li
              key={n.id}
              onClick={() => !n.read && notificationStore.markRead(n.id)}
              className={cn(
                "flex cursor-pointer items-start gap-3 px-4 py-3 text-sm",
                "transition-colors hover:bg-surface-subtle",
                !n.read && n.severity === "conflict_alert" && "bg-red-50 hover:bg-red-50/80",
                !n.read && n.severity === "success"        && "bg-emerald-50 hover:bg-emerald-50/80",
                !n.read && n.severity === "info"           && "bg-brand-50 hover:bg-brand-50/80",
              )}
            >
              {/* Severity icon */}
              {n.severity === "conflict_alert" ? (
                <AlertTriangle  className="mt-0.5 h-4 w-4 shrink-0 text-brand-700" aria-hidden="true" />
              ) : n.severity === "success" ? (
                <CheckCircle2  className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
              ) : (
                <Info           className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              )}

              <div className="min-w-0 flex-1">
                <p className={cn(
                  "font-medium leading-snug",
                  n.severity === "conflict_alert" ? "text-brand-800" : "text-slate-800",
                )}>
                  {isRtl ? n.titleAr : n.titleEn}
                </p>
                <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">
                  {isRtl ? n.bodyAr : n.bodyEn}
                </p>
                <p className="mt-1 text-[10px] text-slate-400">
                  {relativeTime(n.timestamp, isRtl)}
                </p>
              </div>

              {/* Unread dot */}
              {!n.read && (
                <span
                  className={cn(
                    "mt-1.5 h-2 w-2 shrink-0 rounded-full",
                    n.severity === "conflict_alert" ? "bg-brand-700" : "bg-emerald-500",
                  )}
                  aria-label={isRtl ? "غير مقروء" : "Unread"}
                />
              )}
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
