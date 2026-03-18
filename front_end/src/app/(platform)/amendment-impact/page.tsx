"use client";

import { useMemo, useState } from "react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { v2Api } from "@/lib/api";
import { EmptyState, MetricCard, SectionCard, SeverityBadge } from "@/components/legal-intelligence/ResultBlocks";
import LawSlugField from "@/components/legal-intelligence/LawSlugField";
import ResultProvenance from "@/components/legal-intelligence/ResultProvenance";
import VerificationBadge from "@/components/legal-intelligence/VerificationBadge";
import {
  asArray,
  asNumber,
  asRecord,
  asString,
  formatVerifiedNumber,
  formatVerifiedPercent,
  shortText,
} from "@/lib/legalIntelligence";
import { pushRecentLaw, resolveLawInput } from "@/lib/legislationSearch";

export default function AmendmentImpactPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [docSlug, setDocSlug] = useState("");
  const [proposedChange, setProposedChange] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [resolvedDocSlug, setResolvedDocSlug] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docSlug.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    setResolvedDocSlug("");
    try {
      const resolution = await resolveLawInput(docSlug);
      if (resolution.status === "not_found") {
        setError(isRtl ? "لم يتم العثور على تشريع مطابق" : "No matching law was found");
        return;
      }
      if (resolution.status === "ambiguous") {
        const suggestions = resolution.matches
          .slice(0, 3)
          .map((row) => row.title_ar || row.title_en || row.doc_slug)
          .join("، ");
        setError(
          isRtl
            ? `المدخل غير محدد. اختر قانونًا أدق من النتائج: ${suggestions}`
            : `Ambiguous input. Please select a more specific law: ${suggestions}`
        );
        return;
      }
      const resolved = resolution.docSlug;
      setResolvedDocSlug(resolved);
      pushRecentLaw(resolved, docSlug);
      const res = await v2Api.amendmentImpact.analyze({
        source_doc_slug: resolved,
        proposed_change: proposedChange.trim() || undefined,
      });
      setResult(res.data as Record<string, unknown>);
    } catch (err) {
      setError(isRtl ? "فشل في تحليل الأثر" : "Failed to analyze impact");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const summary = useMemo(() => asRecord(result?.summary), [result]);
  const metrics = useMemo(() => asRecord(result?.metrics), [result]);
  const diagnostics = useMemo(() => asRecord(result?.diagnostics), [result]);
  const confidence = useMemo(() => asRecord(result?.confidence), [result]);
  const impacts = useMemo(() => asArray<Record<string, unknown>>(result?.impacts), [result]);
  const hasVerifiedImpactData = String(summary.verified_data_available).toLowerCase() === "true";

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">
            {isRtl ? "إشارات الأثر التشريعي" : "Legislative Impact Signals"}
          </h1>
          <p className="page-subtitle">
            {isRtl
              ? "تحليل كيف يؤثر تعديل قانون ما على التشريعات المرتبطة."
              : "Analyze how amending one law cascades across related legislation."}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <LawSlugField
            id="amendment-doc-slug"
            label={isRtl ? "اسم التشريع أو المعرّف" : "Law Name or Identifier"}
            value={docSlug}
            onChange={setDocSlug}
            isRtl={isRtl}
            placeholderAr="اختر تشريعاً من القائمة أو اكتب slug (مثال: law-2025-13)"
            placeholderEn="Select a law from real data or type slug (e.g. law-2025-13)"
          />
          <div>
            <label className="mb-1 block text-sm font-semibold text-slate-700">
              {isRtl ? "التعديل المقترح (اختياري)" : "Proposed Change (optional)"}
            </label>
            <textarea
              id="amendment-proposed-change"
              value={proposedChange}
              onChange={(e) => setProposedChange(e.target.value)}
              rows={3}
              placeholder={isRtl ? "صف التعديل المقترح..." : "Describe the proposed amendment..."}
              className="w-full rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-sm text-slate-800 focus:border-brand-700 focus:outline-none focus:ring-1 focus:ring-brand-700"
            />
          </div>
          <button
            id="amendment-submit"
            type="submit"
            disabled={loading || !docSlug.trim()}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading
              ? isRtl
                ? "جارٍ التحليل..."
                : "Analyzing..."
              : isRtl
              ? "تحليل الأثر"
              : "Analyze Impact"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {result && (
          <>
            <ResultProvenance
              isRtl={isRtl}
              runId={result.run_id}
              traceId={asRecord(result.explainability).trace_id}
              sourceDocSlug={result.source_doc_slug || resolvedDocSlug}
              verification={hasVerifiedImpactData ? "verified" : "unavailable"}
            />
            <SectionCard
              title={isRtl ? "الملخص التنفيذي" : "Executive Summary"}
              subtitle={
                hasVerifiedImpactData
                  ? asString(summary.text, isRtl ? "تم توليد الملخص من بيانات قانونية موثقة." : "Summary generated from verified legal data.")
                  : isRtl
                  ? "لا توجد بيانات موثقة كافية لهذا التحليل حالياً."
                  : "No verified source data is currently available for this impact analysis."
              }
            >
              <div className="mb-3">
                <VerificationBadge level={hasVerifiedImpactData ? "verified" : "unavailable"} isRtl={isRtl} />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "إجمالي التأثيرات" : "Total Impacts"}
                  value={formatVerifiedNumber(summary.total_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="info"
                />
                <MetricCard
                  label={isRtl ? "تأثيرات مباشرة" : "Direct"}
                  value={formatVerifiedNumber(summary.direct_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="danger"
                />
                <MetricCard
                  label={isRtl ? "تأثيرات غير مباشرة" : "Indirect"}
                  value={formatVerifiedNumber(summary.indirect_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="warning"
                />
                <MetricCard
                  label={isRtl ? "تأثيرات احتمالية" : "Speculative"}
                  value={formatVerifiedNumber(summary.speculative_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "الثقة العامة" : "Overall Confidence"}
                  value={formatVerifiedPercent(confidence.overall, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="success"
                />
                <MetricCard
                  label={isRtl ? "المسارات المفحوصة" : "Paths Evaluated"}
                  value={formatVerifiedNumber(metrics.paths_evaluated, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
              </div>
              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "الوثائق المفحوصة" : "Documents Scanned"}
                  value={formatVerifiedNumber(metrics.documents_scanned, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "العلاقات المفحوصة" : "Relationships Scanned"}
                  value={formatVerifiedNumber(metrics.relationships_scanned, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "معرّف التشغيل" : "Run ID"}
                  value={shortText(result.run_id, 18)}
                  hint={asString(result.source_doc_slug, "")}
                />
              </div>
            </SectionCard>

            {asArray<string>(diagnostics.missing_data).length > 0 ? (
              <SectionCard
                title={isRtl ? "تشخيص البيانات الناقصة" : "Missing Data Diagnostics"}
                subtitle={isRtl ? "أسباب غياب نتائج موثقة أو انخفاض التغطية." : "Why verified impact outputs may be missing or limited."}
              >
                <ul className="space-y-2 text-sm text-slate-700">
                  {asArray<string>(diagnostics.missing_data).map((row, idx) => (
                    <li key={`${row}-${idx}`} className="rounded-lg border border-border bg-surface-subtle px-3 py-2">
                      {row}
                    </li>
                  ))}
                </ul>
              </SectionCard>
            ) : null}

            <SectionCard
              title={isRtl ? "القوانين المتأثرة" : "Impacted Laws"}
              subtitle={isRtl ? "عرض أعلى القوانين المتأثرة مرتبة حسب الدرجة." : "Top impacted laws sorted by impact score."}
            >
              {impacts.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد نتائج تأثير" : "No impacts detected"}
                  description={
                    isRtl
                      ? "غيّر المدخلات أو زد عمق التحليل للحصول على نتائج أوسع."
                      : "Try another law slug or increase analysis depth for broader coverage."
                  }
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="border-b border-border bg-surface-subtle text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3 text-start">{isRtl ? "القانون" : "Law"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "النوع" : "Type"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الحدة" : "Severity"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الدرجة" : "Score"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الثقة" : "Confidence"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "التوصية" : "Recommendation"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {impacts.slice(0, 30).map((impact, idx) => (
                        <tr key={`${asString(impact.target_doc_slug, "law")}-${idx}`} className="align-top">
                          <td className="px-3 py-3 font-medium text-slate-800">{asString(impact.target_doc_slug)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(impact.impact_type)}</td>
                          <td className="px-3 py-3">
                            <SeverityBadge value={asString(impact.severity, "unknown")} />
                          </td>
                          <td className="px-3 py-3 text-slate-700">{asNumber(impact.impact_score, 0).toFixed(3)}</td>
                          <td className="px-3 py-3 text-slate-700">{formatVerifiedPercent(impact.confidence, locale, isRtl ? "غير متاح" : "N/A")}</td>
                          <td className="px-3 py-3 text-xs text-slate-600">{shortText(impact.review_recommendation, 120)}</td>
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
