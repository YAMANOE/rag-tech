"use client";

/**
 * StatsCard.tsx — KPI card for the Dashboard.
 */

import type { LucideIcon } from "lucide-react";
import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import { cn } from "@/lib/utils";

interface StatsCardProps {
  label:       string;
  value:       string | number;
  icon:        LucideIcon;
  trend?:      "up" | "down" | "neutral";
  trendValue?: string;
  colorClass?: string; // Tailwind bg-* class for the icon badge
}

export default function StatsCard({
  label,
  value,
  icon: Icon,
  trend,
  trendValue,
  colorClass = "bg-brand-100 text-brand-700",
}: StatsCardProps) {
  const TrendIcon =
    trend === "up"
      ? TrendingUp
      : trend === "down"
      ? TrendingDown
      : Minus;

  const trendColor =
    trend === "up"
      ? "text-emerald-600"
      : trend === "down"
      ? "text-red-500"
      : "text-slate-400";

  return (
    <div className="flex items-start gap-4 rounded-xl border border-border bg-surface p-5 shadow-card">
      <div className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-lg", colorClass)}>
        <Icon className="h-6 w-6" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-medium uppercase tracking-widest text-slate-500">
          {label}
        </p>
        <p className="mt-1 text-3xl font-bold tabular-nums text-slate-900">
          {value}
        </p>
        {trend && trendValue && (
          <p className={cn("mt-1 flex items-center gap-1 text-xs font-medium", trendColor)}>
            <TrendIcon className="h-3 w-3" />
            {trendValue}
          </p>
        )}
      </div>
    </div>
  );
}
