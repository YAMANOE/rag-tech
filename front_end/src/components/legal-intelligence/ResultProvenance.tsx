"use client";

import { asString, shortText } from "@/lib/legalIntelligence";
import VerificationBadge, { type VerificationLevel } from "@/components/legal-intelligence/VerificationBadge";

interface ResultProvenanceProps {
  isRtl: boolean;
  runId?: unknown;
  traceId?: unknown;
  sourceDocSlug?: unknown;
  sourceRefs?: Array<{ law?: string; article?: string; relation?: string }>;
  verification?: VerificationLevel;
}

export default function ResultProvenance({
  isRtl,
  runId,
  traceId,
  sourceDocSlug,
  sourceRefs = [],
  verification = "verified",
}: ResultProvenanceProps) {
  return (
    <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900">
      <p className="font-semibold">
        {isRtl ? "مصدر النتيجة (بيانات فعلية)" : "Result Provenance (Real Data)"}
      </p>
      <div className="mt-1">
        <VerificationBadge level={verification} isRtl={isRtl} />
      </div>
      <div className="mt-1 grid grid-cols-1 gap-1 sm:grid-cols-3">
        <p>
          <span className="font-semibold">{isRtl ? "التشريع" : "Law"}: </span>
          {asString(sourceDocSlug, "—")}
        </p>
        <p>
          <span className="font-semibold">{isRtl ? "Run" : "Run"}: </span>
          {shortText(runId, 18)}
        </p>
        <p>
          <span className="font-semibold">{isRtl ? "Trace" : "Trace"}: </span>
          {shortText(traceId, 18)}
        </p>
      </div>
      {sourceRefs.length > 0 ? (
        <div className="mt-2 space-y-1">
          {sourceRefs.slice(0, 5).map((ref, idx) => (
            <p key={`${ref.law || "law"}-${idx}`} className="text-[11px] text-sky-800">
              {asString(ref.law, "—")} {ref.article ? `· ${ref.article}` : ""} {ref.relation ? `· ${ref.relation}` : ""}
            </p>
          ))}
        </div>
      ) : null}
    </div>
  );
}
