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

type FindingBucket = {
  key: string;
  labelAr: string;
  labelEn: string;
};

const FINDING_BUCKETS: FindingBucket[] = [
  { key: "conflict_findings", labelAr: "تعارضات", labelEn: "Conflicts" },
  { key: "overlap_findings", labelAr: "تداخلات", labelEn: "Overlaps" },
  { key: "terminology_findings", labelAr: "مصطلحات", labelEn: "Terminology" },
  { key: "structural_findings", labelAr: "هيكلية", labelEn: "Structural" },
  { key: "missing_reference_findings", labelAr: "مراجع ناقصة", labelEn: "Missing References" },
];

export default function DraftingPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [draftText, setDraftText] = useState("");
  const [contextDocSlug, setContextDocSlug] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [resolvedContextSlug, setResolvedContextSlug] = useState("");

  const handleReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftText.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    setResolvedContextSlug("");
    try {
      const contextResolution = contextDocSlug.trim()
        ? await resolveLawInput(contextDocSlug)
        : { status: "not_found" as const, matches: [] };
      if (contextDocSlug.trim() && contextResolution.status === "not_found") {
        setError(isRtl ? "لم يتم العثور على تشريع السياق" : "Context law was not found");
        return;
      }
      if (contextDocSlug.trim() && contextResolution.status === "ambiguous") {
        const suggestions = contextResolution.matches
          .slice(0, 3)
          .map((row) => row.title_ar || row.title_en || row.doc_slug)
          .join("، ");
        setError(
          isRtl
            ? `تشريع السياق غير محدد. اختر نتيجة أدق: ${suggestions}`
            : `Context law is ambiguous. Please pick a more specific result: ${suggestions}`
        );
        return;
      }
      const resolvedContext = contextResolution.status === "resolved" ? contextResolution.docSlug : null;
      setResolvedContextSlug(resolvedContext ?? "");
      if (resolvedContext) pushRecentLaw(resolvedContext, contextDocSlug);
      const res = await v2Api.drafting.review({
        draft_text: draftText.trim(),
        context_doc_slug: resolvedContext || undefined,
      });
      setResult(res.data as Record<string, unknown>);
    } catch (err) {
      setError(isRtl ? "فشل في مراجعة المسودة" : "Failed to review draft");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const confidence = useMemo(() => asRecord(result?.confidence), [result]);
  const explainability = useMemo(() => asRecord(result?.explainability), [result]);
  const affectedLaws = useMemo(() => asArray<string>(result?.affected_laws), [result]);
  const reviewEntities = useMemo(
    () => asArray<string>(result?.suggested_follow_up_review_entities),
    [result]
  );

  const bucketRows = useMemo(
    () =>
      FINDING_BUCKETS.map((bucket) => ({
        ...bucket,
        items: asArray<Record<string, unknown>>(result?.[bucket.key]),
      })),
    [result]
  );

  const findingsTotal = useMemo(
    () => bucketRows.reduce((sum, bucket) => sum + bucket.items.length, 0),
    [bucketRows]
  );

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "دعم الصياغة التشريعية" : "Drafting Support"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "مساعد ذكي لمراجعة مسودات التشريعات واكتشاف التداخلات والغموض."
              : "AI assistant reviewing draft legislation for overlaps and ambiguities."}
          </p>
        </div>

        <form onSubmit={handleReview} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <LawSlugField
            id="drafting-context-doc"
            label={isRtl ? "اسم تشريع السياق أو المعرّف (اختياري)" : "Context Law Name or Identifier (optional)"}
            value={contextDocSlug}
            onChange={setContextDocSlug}
            isRtl={isRtl}
          />
          <div>
            <label className="mb-1 block text-sm font-semibold text-slate-700">{isRtl ? "نص المسودة" : "Draft Text"}</label>
            <textarea
              id="drafting-text"
              value={draftText}
              onChange={(e) => setDraftText(e.target.value)}
              rows={8}
              placeholder={isRtl ? "الصق نص مسودة التشريع هنا..." : "Paste your draft legislation text here..."}
              className="w-full rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-sm text-slate-800 focus:border-brand-700 focus:outline-none focus:ring-1 focus:ring-brand-700"
            />
          </div>
          <button
            id="drafting-submit"
            type="submit"
            disabled={loading || !draftText.trim()}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading ? (isRtl ? "جارٍ المراجعة..." : "Reviewing...") : isRtl ? "مراجعة المسودة" : "Review Draft"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {result && (
          <>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              {isRtl
                ? "نتائج هذه الصفحة هي مساعدة صياغية مولّدة وليست إثباتًا قانونيًا نهائيًا. الأدلة المسترجعة تُعرض كمراجع داعمة."
                : "This page provides generated drafting assistance, not final legal facts. Retrieved evidence is shown as supporting context."}
            </div>
            <ResultProvenance
              isRtl={isRtl}
              runId={result.run_id}
              traceId={explainability.trace_id}
              sourceDocSlug={resolvedContextSlug || contextDocSlug}
            />
            <SectionCard
              title={isRtl ? "ملخص الجودة" : "Quality Summary"}
              subtitle={isRtl ? "نتيجة عامة للمسودة والملاحظات المكتشفة." : "Overall draft quality and discovered findings."}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "درجة الجودة" : "Quality Score"}
                  value={formatVerifiedNumber(result.quality_score, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="success"
                />
                <MetricCard
                  label={isRtl ? "إجمالي الملاحظات" : "Total Findings"}
                  value={formatVerifiedNumber(findingsTotal, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone={findingsTotal > 0 ? "warning" : "success"}
                />
                <MetricCard
                  label={isRtl ? "القوانين المتأثرة" : "Affected Laws"}
                  value={formatVerifiedNumber(affectedLaws.length, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "الثقة العامة" : "Overall Confidence"}
                  value={formatVerifiedPercent(confidence.overall, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "معرّف التشغيل" : "Run ID"}
                  value={shortText(result.run_id, 18)}
                />
                <MetricCard
                  label={isRtl ? "معرّف التتبع" : "Trace ID"}
                  value={shortText(explainability.trace_id, 18)}
                />
              </div>
            </SectionCard>

            <SectionCard
              title={isRtl ? "تفاصيل الملاحظات" : "Findings Details"}
              subtitle={isRtl ? "الملاحظات مصنفة حسب نوع المشكلة." : "Findings grouped by issue category."}
            >
              {findingsTotal === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد ملاحظات" : "No findings detected"}
                  description={
                    isRtl
                      ? "المسودة نظيفة بناءً على الفحوصات الحالية."
                      : "The draft appears clean based on current deterministic checks."
                  }
                />
              ) : (
                <div className="space-y-4">
                  {bucketRows
                    .filter((bucket) => bucket.items.length > 0)
                    .map((bucket) => (
                      <div key={bucket.key} className="rounded-xl border border-border bg-surface-subtle p-4">
                        <h3 className="text-sm font-semibold text-slate-900">
                          {isRtl ? bucket.labelAr : bucket.labelEn}
                          <span className="ms-2 text-xs font-normal text-slate-500">({bucket.items.length})</span>
                        </h3>
                        <div className="mt-3 space-y-2">
                          {bucket.items.map((item, idx) => (
                            <article key={`${bucket.key}-${idx}`} className="rounded-lg border border-border bg-white px-3 py-2">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <p className="text-xs font-semibold text-slate-700">{asString(item.type, isRtl ? "ملاحظة" : "Finding")}</p>
                                <SeverityBadge value={asString(item.severity, "minor")} />
                              </div>
                              <p className="mt-2 text-sm text-slate-700">{asString(item.message)}</p>
                              {asString(item.doc_slug, "") !== "" ? (
                                <p className="mt-1 text-xs text-slate-500">
                                  {isRtl ? "مرجع" : "Reference"}: {asString(item.doc_slug)}
                                </p>
                              ) : null}
                            </article>
                          ))}
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "المراجع المقترحة للمراجعة" : "Suggested Review Entities"}
              subtitle={isRtl ? "جهات يوصى بإشراكها قبل الإقرار النهائي." : "Stakeholders recommended before final approval."}
            >
              {reviewEntities.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد جهات مقترحة" : "No entities suggested"}
                  description={isRtl ? "لم يتم إرجاع جهات متابعة لهذه المسودة." : "No review entities were returned for this draft."}
                />
              ) : (
                <div className="flex flex-wrap gap-2">
                  {reviewEntities.map((entity, idx) => (
                    <span key={`${entity}-${idx}`} className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-sky-700">
                      {entity}
                    </span>
                  ))}
                </div>
              )}
            </SectionCard>
          </>
        )}
      </div>
    </ProtectedRoute>
  );
}
