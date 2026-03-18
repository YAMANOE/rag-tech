"use client";

import { useMemo, useState } from "react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { v2Api } from "@/lib/api";
import { EmptyState, MetricCard, SectionCard, StatusBadge } from "@/components/legal-intelligence/ResultBlocks";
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

export default function ObligationsPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [docSlug, setDocSlug] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [resolvedDocSlug, setResolvedDocSlug] = useState("");

  const handleExtract = async (e: React.FormEvent) => {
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
      const res = await v2Api.obligations.extract({ doc_slug: resolved });
      setResult(res.data as Record<string, unknown>);
    } catch (err) {
      setError(isRtl ? "فشل في استخراج الالتزامات" : "Failed to extract obligations");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const obligations = useMemo(() => asArray<Record<string, unknown>>(result?.obligations), [result]);
  const explainability = useMemo(() => asRecord(result?.explainability), [result]);
  const confidence = useMemo(() => asRecord(result?.confidence), [result]);

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "استخراج الالتزامات القانونية" : "Obligation Extraction"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "استخرج الالتزامات القانونية آلياً من النصوص التنظيمية."
              : "Automatically extract legal obligations from regulatory text."}
          </p>
        </div>

        <form onSubmit={handleExtract} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <LawSlugField
            id="oblig-doc-slug"
            label={isRtl ? "اسم التشريع أو المعرّف" : "Law Name or Identifier"}
            value={docSlug}
            onChange={setDocSlug}
            isRtl={isRtl}
            placeholderAr="اختر تشريعاً من القائمة أو اكتب slug"
            placeholderEn="Select a law from real data or type slug"
          />
          <button
            id="oblig-submit"
            type="submit"
            disabled={loading || !docSlug.trim()}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading ? (isRtl ? "جارٍ الاستخراج..." : "Extracting...") : isRtl ? "استخراج الالتزامات" : "Extract Obligations"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {result && (
          <>
            <ResultProvenance
              isRtl={isRtl}
              runId={result.run_id}
              traceId={explainability.trace_id}
              sourceDocSlug={resolvedDocSlug || docSlug}
              verification={obligations.length > 0 ? "verified" : "unavailable"}
            />
            <SectionCard
              title={isRtl ? "ملخص الاستخراج" : "Extraction Summary"}
              subtitle={isRtl ? "نظرة سريعة على نتيجة التحليل." : "Quick view of extraction outcome."}
            >
              <div className="mb-3">
                <VerificationBadge level={obligations.length > 0 ? "verified" : "unavailable"} isRtl={isRtl} />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "الالتزامات المكتشفة" : "Obligations Found"}
                  value={formatVerifiedNumber(result.obligations_found, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="info"
                />
                <MetricCard
                  label={isRtl ? "الوثائق المفحوصة" : "Documents Scanned"}
                  value={formatVerifiedNumber(result.documents_scanned, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "تم حفظها" : "Persisted"}
                  value={formatVerifiedNumber(result.persisted, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="success"
                />
                <MetricCard
                  label={isRtl ? "نطاق المعالجة" : "Scope"}
                  value={asString(result.scope, "—")}
                />
                <MetricCard
                  label={isRtl ? "الثقة العامة" : "Overall Confidence"}
                  value={formatVerifiedPercent(confidence.overall, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "معرّف التتبع" : "Trace ID"}
                  value={shortText(explainability.trace_id, 18)}
                />
              </div>
            </SectionCard>

            <SectionCard
              title={isRtl ? "الالتزامات المستخرجة" : "Extracted Obligations"}
              subtitle={isRtl ? "تفاصيل الالتزامات مع الحقول الأساسية." : "Detailed obligations with primary compliance fields."}
            >
              {obligations.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لم يتم العثور على التزامات" : "No obligations found"}
                  description={
                    isRtl
                      ? "يمكن أن يكون النص لا يحتوي على صياغات إلزامية واضحة."
                      : "The selected document may not contain explicit obligation patterns."
                  }
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="border-b border-border bg-surface-subtle text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3 text-start">{isRtl ? "التشريع" : "Law"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "المادة/القسم" : "Section"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "نص الالتزام" : "Obligation"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الجهة الملزمة" : "Party"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "المهلة" : "Deadline"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الثقة" : "Confidence"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الحالة" : "Status"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {obligations.slice(0, 60).map((obligation, idx) => (
                        <tr key={`${asString(obligation.section_id, "sec")}-${idx}`} className="align-top">
                          <td className="px-3 py-3 font-medium text-slate-800">{asString(obligation.doc_slug)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(obligation.section_id)}</td>
                          <td className="px-3 py-3 text-xs text-slate-700">{shortText(obligation.obligation_text, 140)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(obligation.obligated_party)}</td>
                          <td className="px-3 py-3 text-slate-700">{asString(obligation.deadline_text)}</td>
                          <td className="px-3 py-3 text-slate-700">{formatVerifiedPercent(asNumber(obligation.confidence, Number.NaN), locale, isRtl ? "غير متاح" : "N/A")}</td>
                          <td className="px-3 py-3">
                            <StatusBadge value={asString(obligation.status, "unknown")} />
                          </td>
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
