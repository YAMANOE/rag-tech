"use client";

/**
 * Sidebar.tsx
 * ─────────────────────────────────────────────────────────────────────────────
 * RTL-first, permission-filtered sidebar for the Jordan National Policy
 * Intelligence Platform.
 *
 * RTL/LTR strategy
 * ─────────────────
 * All spacing, borders, and positioning use Tailwind logical properties
 * (ps-*, pe-*, ms-*, me-*, start-*, end-*, border-s-*, border-e-*) so the
 * layout flips automatically when <html dir="rtl"> is set by AuthContext.
 *
 * Permission gating
 * ─────────────────
 * Each nav item declares the permissions required to see it. The `useGate`
 * hook checks against the signed-in user's permission set; items that fail
 * are simply not rendered — no flicker, no layout shift.
 * "Audit Logs" is hidden unless the user has the `audit.read` permission.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  Upload,
  ScrollText,
  Users,
  ChevronLeft,
  ChevronRight,
  Bot,
  GitCompare,
  History,
  ClipboardList,
  AlertTriangle,
  FileEdit,
  FlaskConical,
  Info,
} from "lucide-react";

import { cn }       from "@/lib/utils";
import { useAuth }  from "@/contexts/AuthContext";
import { useGate }  from "@/hooks/usePermission";
import type { Permission } from "@/types/auth";

// ─── Nav item definitions ─────────────────────────────────────────────────────
// Arabic is the primary language; English is the fallback for LTR mode.

const NAV_ITEMS: {
  href:        string;
  labelAr:     string;
  labelEn:     string;
  icon:        React.ElementType;
  permissions: Permission[];
}[] = [
  {
    href:        "/legislation",
    labelAr:     "التشريعات",
    labelEn:     "Legislation",
    icon:        BookOpen,
    permissions: ["regulation.read"],
  },
  {
    href:        "/legislation/upload",
    labelAr:     "رفع تشريع",
    labelEn:     "Upload Legislation",
    icon:        Upload,
    // Visible only to users who have regulation.upload (typically non-viewers)
    permissions: ["regulation.upload"],
  },
  {
    href:        "/admin",
    labelAr:     "لوحة التحليل",
    labelEn:     "Analytics",
    icon:        Users,
    permissions: ["user.read"],
  },
  {
    // Requires `audit.read` — granted to admins/reviewers, hidden for viewers
    href:        "/admin/audit-logs",
    labelAr:     "سجلات التدقيق",
    labelEn:     "Audit Logs",
    icon:        ScrollText,
    permissions: ["audit.read"],
  },
  {
    // Super Admin only — requires user.write
    href:        "/admin/manage-users",
    labelAr:     "إدارة المسؤولين",
    labelEn:     "Admin Management",
    icon:        Users,
    permissions: ["user.write"],
  },
];

const LEGAL_INTELLIGENCE_ITEMS: typeof NAV_ITEMS = [
  {
    href:        "/amendment-impact",
    labelAr:     "إشارات الأثر التشريعي",
    labelEn:     "Legislative Impact Signals",
    icon:        GitCompare,
    permissions: ["regulation.read"],
  },
  {
    href:        "/time-machine",
    labelAr:     "آلة الزمن",
    labelEn:     "Time Machine",
    icon:        History,
    permissions: ["regulation.read"],
  },
  {
    href:        "/obligations",
    labelAr:     "الالتزامات",
    labelEn:     "Obligations",
    icon:        ClipboardList,
    permissions: ["regulation.read"],
  },
  {
    href:        "/conflicts-v2",
    labelAr:     "تعارضات قانونية محتملة",
    labelEn:     "Potential Legal Conflicts",
    icon:        AlertTriangle,
    permissions: ["conflict.read"],
  },
  {
    href:        "/drafting",
    labelAr:     "دعم الصياغة",
    labelEn:     "Drafting Support",
    icon:        FileEdit,
    permissions: ["regulation.read"],
  },
  {
    href:        "/simulations",
    labelAr:     "محاكاة السيناريو",
    labelEn:     "Scenario Simulation",
    icon:        FlaskConical,
    permissions: ["regulation.read"],
  },
];

const SUPPORT_ITEMS: typeof NAV_ITEMS = [
  {
    href:        "/methodology",
    labelAr:     "حول المنصة والمنهجية",
    labelEn:     "Platform Methodology",
    icon:        Info,
    permissions: ["regulation.read"],
  },
  {
    href:        "/assistant",
    labelAr:     "مساعد البحث القانوني",
    labelEn:     "Legal Research Copilot",
    icon:        Bot,
    permissions: ["assistant.query"],
  },
];

// ─── Props ────────────────────────────────────────────────────────────────────

interface SidebarProps {
  isCollapsed: boolean;
  onToggle:    () => void;
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function Sidebar({ isCollapsed, onToggle }: SidebarProps) {
  const pathname = usePathname();
  const { user }  = useAuth();
  const isRtl     = user?.preferredLang === "ar";

  return (
    <aside
      aria-label={isRtl ? "التنقل الرئيسي" : "Primary navigation"}
      style={{ background: "linear-gradient(180deg, #8B0000 0%, #4A0000 45%, #1A0000 100%)" }}
      className={cn(
        // Jordanian Heritage panel — deep red-shemagh to near-black
        "relative flex h-screen flex-col text-white",
        // Logical border on END edge — soft petra-gold tint
        "border-e border-e-[#5C0000]",
        "transition-[width] duration-300 ease-in-out",
        isCollapsed ? "w-16" : "w-60"
      )}
    >
      {/* ── Brand / logo ──────────────────────────────────────────────────── */}
      <div
        className={cn(
          "flex h-16 shrink-0 items-center gap-2.5 border-b border-b-[#5C0000] px-3",
          isCollapsed && "justify-center px-0"
        )}
      >
        {/* Seven-pointed star + الانس monogram */}
        <div
          className={cn(
            "flex shrink-0 items-center justify-center rounded-lg",
            "bg-[#6D0000] shadow-md",
            isCollapsed ? "h-10 w-10" : "h-9 w-9"
          )}
        >
          <svg
            viewBox="0 0 24 24"
            className="h-5 w-5"
            fill="#D2B48C"
            aria-hidden="true"
          >
            {/* Jordanian seven-pointed star */}
            <polygon points="12,2 13.74,8.4 19.82,5.77 15.9,11.11 21.75,14.22 15.13,14.49 16.34,21.01 12,16 7.66,21.01 8.87,14.49 2.25,14.22 8.1,11.11 4.18,5.77 10.26,8.4" />
          </svg>
        </div>

        {!isCollapsed && (
          <div className="min-w-0">
            {/* الْأُنْس — El Messiri calligraphic feel */}
            <p className="font-arabic truncate text-lg font-bold leading-tight text-[#D2B48C]">
              الْأُنْس
            </p>
            <p className="truncate text-[10px] font-medium leading-tight text-red-200/70">
              {isRtl ? "المملكة الأردنية الهاشمية" : "Hashemite Kingdom of Jordan"}
            </p>
          </div>
        )}
      </div>

      {/* ── Nav section label ──────────────────────────────────────────────── */}
      {!isCollapsed && (
        <p className="mt-5 px-4 text-[10px] font-semibold uppercase tracking-[0.15em] text-[#D2B48C]/60 select-none">
          {isRtl ? "القائمة الرئيسية" : "Main Menu"}
        </p>
      )}

      {/* ── Navigation links ───────────────────────────────────────────────── */}
      <nav className="mt-2 flex-1 overflow-y-auto">
        <ul role="list" className="space-y-0.5 px-2 pb-4">
          {NAV_ITEMS.map((item) => (
            <NavItem
              key={item.href}
              item={item}
              pathname={pathname}
              isCollapsed={isCollapsed}
              isRtl={isRtl}
            />
          ))}
        </ul>

        {!isCollapsed && (
          <p className="mt-2 px-4 text-[10px] font-semibold uppercase tracking-[0.15em] text-[#D2B48C]/60 select-none">
            {isRtl ? "الذكاء القانوني" : "Legal Intelligence"}
          </p>
        )}
        <ul role="list" className="mt-1 space-y-0.5 px-2 pb-4">
          {LEGAL_INTELLIGENCE_ITEMS.map((item) => (
            <NavItem
              key={item.href}
              item={item}
              pathname={pathname}
              isCollapsed={isCollapsed}
              isRtl={isRtl}
            />
          ))}
        </ul>

        {!isCollapsed && (
          <p className="mt-2 px-4 text-[10px] font-semibold uppercase tracking-[0.15em] text-[#D2B48C]/60 select-none">
            {isRtl ? "الدعم" : "Support"}
          </p>
        )}
        <ul role="list" className="mt-1 space-y-0.5 px-2 pb-4">
          {SUPPORT_ITEMS.map((item) => (
            <NavItem
              key={item.href}
              item={item}
              pathname={pathname}
              isCollapsed={isCollapsed}
              isRtl={isRtl}
            />
          ))}
        </ul>
      </nav>

      {/* ── Collapse / expand toggle ──────────────────────────────────────── */}
      {/*
        Positioned on the END edge using logical classes so it always sits
        flush against the outer edge of the sidebar in both directions.
      */}
      <button
        onClick={onToggle}
        aria-label={
          isCollapsed
            ? isRtl ? "توسيع الشريط الجانبي" : "Expand sidebar"
            : isRtl ? "طي الشريط الجانبي"    : "Collapse sidebar"
        }
        className={cn(
          "absolute -end-3 top-[4.5rem] z-10",
          "flex h-6 w-6 items-center justify-center",
          "rounded-full border border-[#5C0000] bg-[#4A0000] text-[#D2B48C]",
          "shadow-sm transition-colors hover:bg-brand-700 hover:text-white",
          "focus-visible:outline-2 focus-visible:outline-[#D2B48C]"
        )}
      >
        <CollapseIcon isCollapsed={isCollapsed} isRtl={isRtl} />
      </button>
    </aside>
  );
}

// ─── Nav item ─────────────────────────────────────────────────────────────────

interface NavItemProps {
  item:        (typeof NAV_ITEMS)[number];
  pathname:    string;
  isCollapsed: boolean;
  isRtl:       boolean;
}

function NavItem({ item, pathname, isCollapsed, isRtl }: NavItemProps) {
  // Permission gate — renders nothing when the user lacks the permission.
  // Returns { allowed: false, loading: true } during bootstrap so the item
  // stays hidden until auth resolves — no permission flash.
  const { allowed, loading } = useGate({ permissions: item.permissions });
  if (!allowed || loading) return null;

  const isActive = pathname === item.href || (
    pathname.startsWith(item.href + "/") &&
    // Don't mark a parent route active when a deeper sibling is the real active page.
    // e.g. don't mark /admin active when /admin/audit-logs is the current path.
    !NAV_ITEMS.some(
      (other) =>
        other.href !== item.href &&
        other.href.startsWith(item.href + "/") &&
        (pathname === other.href || pathname.startsWith(other.href + "/"))
    )
  );

  const Icon     = item.icon;
  const label    = isRtl ? item.labelAr : item.labelEn;

  return (
    <li>
      <Link
        href={item.href}
        title={isCollapsed ? label : undefined}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          // Logical padding keeps the layout symmetric in both directions
          "group relative flex items-center gap-3 rounded-lg ps-3 pe-2 py-2.5",
          "text-sm font-medium transition-colors duration-150",
          // Active: petra-gold accent strip on the START edge
          isActive
            ? [
                "bg-white/10 text-white",
                "border-s-2 border-s-[#D2B48C]",
              ]
            : "text-red-100/75 hover:bg-white/8 hover:text-white border-s-2 border-s-transparent",
          isCollapsed && "justify-center ps-0 pe-0"
        )}
      >
        <Icon
          className={cn(
            "h-[1.125rem] w-[1.125rem] shrink-0",
            isActive ? "text-[#D2B48C]" : "text-red-200/60 group-hover:text-[#D2B48C]"
          )}
          aria-hidden="true"
        />

        {!isCollapsed && (
          <span className="truncate">{label}</span>
        )}

        {/* Active indicator dot — collapsed mode only */}
        {isCollapsed && isActive && (
          <span
            aria-hidden="true"
            className="absolute end-1 top-1 h-1.5 w-1.5 rounded-full bg-[#D2B48C]"
          />
        )}
      </Link>
    </li>
  );
}

// ─── Collapse icon helper ─────────────────────────────────────────────────────
// LTR: collapsed → ChevronRight (open rightward), expanded → ChevronLeft
// RTL: mirrored  — collapsed → ChevronLeft,       expanded → ChevronRight

function CollapseIcon({
  isCollapsed,
  isRtl,
}: {
  isCollapsed: boolean;
  isRtl:       boolean;
}) {
  const Icon =
    isRtl
      ? isCollapsed ? ChevronLeft  : ChevronRight
      : isCollapsed ? ChevronRight : ChevronLeft;
  return <Icon className="h-3 w-3" />;
}
