"use client";

import { cn } from "@/lib/utils";

export type VerificationLevel = "verified" | "inferred" | "generated" | "unavailable";

const tone: Record<VerificationLevel, string> = {
  verified: "border-emerald-200 bg-emerald-50 text-emerald-700",
  inferred: "border-sky-200 bg-sky-50 text-sky-700",
  generated: "border-amber-200 bg-amber-50 text-amber-700",
  unavailable: "border-slate-200 bg-slate-50 text-slate-700",
};

export default function VerificationBadge({
  level,
  isRtl,
}: {
  level: VerificationLevel;
  isRtl?: boolean;
}) {
  const labelsAr: Record<VerificationLevel, string> = {
    verified: "موثق",
    inferred: "مستنتج",
    generated: "مولد",
    unavailable: "غير متوفر",
  };
  const labelsEn: Record<VerificationLevel, string> = {
    verified: "Verified",
    inferred: "Inferred",
    generated: "Generated",
    unavailable: "Unavailable",
  };
  return (
    <span className={cn("inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold", tone[level])}>
      {isRtl ? labelsAr[level] : labelsEn[level]}
    </span>
  );
}
