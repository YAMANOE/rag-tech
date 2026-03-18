"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface MetricCardProps {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "default" | "success" | "warning" | "danger" | "info";
}

const toneClasses: Record<NonNullable<MetricCardProps["tone"]>, string> = {
  default: "border-border bg-surface",
  success: "border-emerald-200 bg-emerald-50",
  warning: "border-amber-200 bg-amber-50",
  danger: "border-rose-200 bg-rose-50",
  info: "border-sky-200 bg-sky-50",
};

export function MetricCard({ label, value, hint, tone = "default" }: MetricCardProps) {
  return (
    <div className={cn("rounded-xl border p-4 shadow-sm", toneClasses[tone])}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-600">{hint}</p> : null}
    </div>
  );
}

export function SectionCard({
  title,
  subtitle,
  children,
  className,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("rounded-2xl border border-border bg-surface p-6 shadow-card", className)}>
      <div className="mb-4">
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        {subtitle ? <p className="mt-1 text-sm text-slate-500">{subtitle}</p> : null}
      </div>
      {children}
    </section>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-border bg-surface-subtle px-4 py-6 text-center">
      <p className="text-sm font-semibold text-slate-700">{title}</p>
      <p className="mt-1 text-xs text-slate-500">{description}</p>
    </div>
  );
}

function badgeClassForSeverity(value: string): string {
  const normalized = value.trim().toLowerCase();
  if (normalized === "critical") return "border-rose-200 bg-rose-50 text-rose-700";
  if (normalized === "major") return "border-amber-200 bg-amber-50 text-amber-700";
  if (normalized === "minor") return "border-emerald-200 bg-emerald-50 text-emerald-700";
  return "border-slate-200 bg-slate-50 text-slate-700";
}

export function SeverityBadge({ value }: { value: string }) {
  return (
    <span className={cn("inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold", badgeClassForSeverity(value))}>
      {value || "unknown"}
    </span>
  );
}

function badgeClassForStatus(value: string): string {
  const normalized = value.trim().toLowerCase();
  if (normalized === "published" || normalized === "approve" || normalized === "approved") {
    return "border-emerald-200 bg-emerald-50 text-emerald-700";
  }
  if (normalized === "review_required" || normalized === "needs_review" || normalized === "pending") {
    return "border-amber-200 bg-amber-50 text-amber-700";
  }
  if (normalized === "overridden" || normalized === "override") {
    return "border-sky-200 bg-sky-50 text-sky-700";
  }
  return "border-slate-200 bg-slate-50 text-slate-700";
}

export function StatusBadge({ value }: { value: string }) {
  return (
    <span className={cn("inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold", badgeClassForStatus(value))}>
      {value || "unknown"}
    </span>
  );
}
