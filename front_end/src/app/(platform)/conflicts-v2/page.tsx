"use client";

import { useMemo, useState } from "react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { v2Api } from "@/lib/api";
import { EmptyState, MetricCard, SectionCard, SeverityBadge } from "@/components/legal-intelligence/ResultBlocks";
import LawSlugField from "@/components/legal-intelligence/LawSlugField";
import ResultProvenance from "@/components/legal-intelligence/ResultProvenance";
import {
  asArray,
  asRecord,
  asString,
  formatVerifiedNumber,
  formatVerifiedPercent,
  shortText,
} from "@/lib/legalIntelligence";
import { pushRecentLaw, resolveLawInput } from "@/lib/legislationSearch";

export default function ConflictsV2Page() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [docSlugA, setDocSlugA] = useState("");
  const [docSlugB, setDocSlugB] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [conflicts, setConflicts] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState("");
  const [resolvedPair, setResolvedPair] = useState<{ a: string; b: string }>({ a: "", b: "" });

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    setConflicts([]);
    setResolvedPair({ a: "", b: "" });

    try {
      const resolutionA = docSlugA.trim() ? await resolveLawInput(docSlugA) : { status: "not_found" as const, matches: [] };
      const resolutionB = docSlugB.trim() ? await resolveLawInput(docSlugB) : { status: "not_found" as const, matches: [] };
      if (docSlugA.trim() && resolutionA.status === "not_found") {
        setError(isRtl ? "لم يتم العثور على التشريع الأول" : "First law was not found");
        return;
      }
      if (docSlugB.trim() && resolutionB.status === "not_found") {
        setError(isRtl ? "لم يتم العثور على التشريع الثاني" : "Second law was not found");
        return;
      }
      if (docSlugA.trim() && resolutionA.status === "ambiguous") {
        const suggestions = resolutionA.matches
          .slice(0, 3)
          .map((row) => row.title_ar || row.title_en || row.doc_slug)
          .join("، ");
        setError(
          isRtl
            ? `التشريع الأول غير محدد. اختر نتيجة أدق: ${suggestions}`
            : `Law A is ambiguous. Please pick a more specific result: ${suggestions}`
        );
        return;
      }
      if (docSlugB.trim() && resolutionB.status === "ambiguous") {
        const suggestions = resolutionB.matches
          .slice(0, 3)
          .map((row) => row.title_ar || row.title_en || row.doc_slug)
          .join("، ");
        setError(
          isRtl
            ? `التشريع الثاني غير محدد. اختر نتيجة أدق: ${suggestions}`
            : `Law B is ambiguous. Please pick a more specific result: ${suggestions}`
        );
        return;
      }
      const resolvedA = resolutionA.status === "resolved" ? resolutionA.docSlug : null;
      const resolvedB = resolutionB.status === "resolved" ? resolutionB.docSlug : null;
      if (resolvedA) pushRecentLaw(resolvedA, docSlugA);
      if (resolvedB) pushRecentLaw(resolvedB, docSlugB);
      setResolvedPair({ a: resolvedA ?? "", b: resolvedB ?? "" });

      const res = await v2Api.conflicts.analyze({
        doc_slug_a: resolvedA || undefined,
        doc_slug_b: resolvedB || undefined,
      });
      const runResult = res.data as Record<string, unknown>;
      setResult(runResult);

      const listParams: Record<string, unknown> = { limit: 120 };
      if (resolvedA) {
        listParams.doc_slug = resolvedA;
      } else if (resolvedB) {
        listParams.doc_slug = resolvedB;
      }

      const listRes = await v2Api.conflicts.list(listParams);
      const listData = asRecord(listRes.data);
      setConflicts(asArray<Record<string, unknown>>(listData.conflicts));
    } catch (err) {
      setError(isRtl ? "فشل في تحليل التعارضات" : "Failed to analyze conflicts");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const metrics = useMemo(() => asRecord(result?.metrics), [result]);
  const explainability = useMemo(() => asRecord(result?.explainability), [result]);

  return (
    <ProtectedRoute requiredPermissions={["conflict.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "تعارضات قانونية محتملة" : "Potential Legal Conflicts"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "تحليل تعارضات متقدم مع تصنيف ومبادئ حل."
              : "Advanced conflict analysis with taxonomy and resolution principles."}
          </p>
        </div>

        <form onSubmit={handleAnalyze} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <LawSlugField
              id="cv2-slug-a"
              label={isRtl ? "اسم التشريع الأول أو المعرّف (اختياري)" : "Law A Name or Identifier (optional)"}
              value={docSlugA}
              onChange={setDocSlugA}
              isRtl={isRtl}
            />
            <LawSlugField
              id="cv2-slug-b"
              label={isRtl ? "اسم التشريع الثاني أو المعرّف (اختياري)" : "Law B Name or Identifier (optional)"}
              value={docSlugB}
              onChange={setDocSlugB}
              isRtl={isRtl}
            />
          </div>
          <button
            id="cv2-submit"
            type="submit"
            disabled={loading}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading ? (isRtl ? "جارٍ التحليل..." : "Analyzing...") : isRtl ? "تحليل التعارضات" : "Analyze Conflicts"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {result && (
          <>
            <ResultProvenance
              isRtl={isRtl}
              runId={result.run_id}
              traceId={explainability.trace_id}
              sourceDocSlug={resolvedPair.a || resolvedPair.b || docSlugA || docSlugB}
            />
            <SectionCard
              title={isRtl ? "ملخص التحليل" : "Analysis Summary"}
              subtitle={isRtl ? "نتيجة تشغيل محرك التعارضات V2." : "Result of the V2 conflict analysis engine."}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "التعارضات المكتشفة" : "Conflicts Found"}
                  value={formatVerifiedNumber(result.conflicts_found, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="danger"
                />
                <MetricCard
                  label={isRtl ? "نسخة الكاشف" : "Detector Version"}
                  value={asString(result.detector_version)}
                />
                <MetricCard
                  label={isRtl ? "معرّف التتبع" : "Trace ID"}
                  value={shortText(explainability.trace_id, 18)}
                  tone="info"
                />
                <MetricCard
                  label={isRtl ? "الوثائق" : "Documents"}
                  value={formatVerifiedNumber(metrics.documents, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "العلاقات" : "Relationships"}
                  value={formatVerifiedNumber(metrics.relationships, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "الإصدارات" : "Versions"}
                  value={formatVerifiedNumber(metrics.versions, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
              </div>
            </SectionCard>

            <SectionCard
              title={isRtl ? "سجل التعارضات" : "Conflict Register"}
              subtitle={
                isRtl
                  ? "تفاصيل التعارضات مع التصنيف والحدة ومبدأ المعالجة المقترح."
                  : "Conflict details with taxonomy, severity, and suggested resolution principle."
              }
            >
              {conflicts.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد تعارضات معروضة" : "No conflicts to display"}
                  description={
                    isRtl
                      ? "قد لا توجد نتائج ضمن الفلتر المحدد أو لم يتم حفظ نتائج التحليل بعد."
                      : "No records matched the filter, or no persisted conflicts were found yet."
                  }
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="border-b border-border bg-surface-subtle text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3 text-start">{isRtl ? "المصدر" : "Source"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الهدف" : "Target"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "التصنيف" : "Taxonomy"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الحدة" : "Severity"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الثقة" : "Confidence"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "مبدأ المعالجة" : "Resolution Principle"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الملخص" : "Summary"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {conflicts.slice(0, 100).map((conflict, idx) => (
                        <tr key={`${asString(conflict.conflict_id, "conflict")}-${idx}`} className="align-top">
                          <td className="px-3 py-3 font-medium text-slate-800">{asString(conflict.source_doc_slug)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(conflict.target_doc_slug)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(conflict.conflict_taxonomy)}</td>
                          <td className="px-3 py-3">
                            <SeverityBadge value={asString(conflict.severity, "unknown")} />
                          </td>
                          <td className="px-3 py-3 text-slate-700">{formatVerifiedPercent(conflict.confidence, locale, isRtl ? "غير متاح" : "N/A")}</td>
                          <td className="px-3 py-3 text-xs text-slate-700">{asString(conflict.resolution_principle)}</td>
                          <td className="px-3 py-3 text-xs text-slate-600">{shortText(conflict.explanation_summary, 140)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>
          </>
        )}
      </div>
    </ProtectedRoute>
  );
}
