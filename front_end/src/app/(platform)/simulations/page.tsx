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

const MODES = ["amendment", "replacement", "fragment", "clause"] as const;

export default function SimulationsPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [proposal, setProposal] = useState("");
  const [targetDocSlug, setTargetDocSlug] = useState("");
  const [mode, setMode] = useState<(typeof MODES)[number]>("amendment");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [resolvedTargetSlug, setResolvedTargetSlug] = useState("");

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!proposal.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    setResolvedTargetSlug("");
    try {
      const targetResolution = targetDocSlug.trim()
        ? await resolveLawInput(targetDocSlug)
        : { status: "not_found" as const, matches: [] };
      if (targetDocSlug.trim() && targetResolution.status === "not_found") {
        setError(isRtl ? "لم يتم العثور على التشريع الهدف" : "Target law was not found");
        return;
      }
      if (targetDocSlug.trim() && targetResolution.status === "ambiguous") {
        const suggestions = targetResolution.matches
          .slice(0, 3)
          .map((row) => row.title_ar || row.title_en || row.doc_slug)
          .join("، ");
        setError(
          isRtl
            ? `التشريع الهدف غير محدد. اختر نتيجة أدق: ${suggestions}`
            : `Target law is ambiguous. Please pick a more specific result: ${suggestions}`
        );
        return;
      }
      const resolvedTarget = targetResolution.status === "resolved" ? targetResolution.docSlug : null;
      setResolvedTargetSlug(resolvedTarget ?? "");
      if (resolvedTarget) pushRecentLaw(resolvedTarget, targetDocSlug);
      const res = await v2Api.simulations.whatIf({
        proposal_text: proposal.trim(),
        mode,
        target_doc_slug: resolvedTarget || undefined,
      });
      setResult(res.data as Record<string, unknown>);
    } catch (err) {
      setError(isRtl ? "فشل في تشغيل المحاكاة" : "Failed to run simulation");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const summary = useMemo(() => asRecord(result?.summary), [result]);
  const confidence = useMemo(() => asRecord(result?.confidence), [result]);
  const explainability = useMemo(() => asRecord(result?.explainability), [result]);
  const findings = useMemo(() => asArray<Record<string, unknown>>(result?.findings), [result]);
  const impactedLaws = useMemo(() => asArray<string>(summary.impacted_laws), [summary]);
  const reviewers = useMemo(() => asArray<string>(result?.recommended_reviewers), [result]);
  const impactReport = useMemo(() => asRecord(result?.impact_report), [result]);
  const impactSummary = useMemo(() => asRecord(impactReport.summary), [impactReport]);

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "محاكاة السيناريو" : "Scenario Simulation"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "محاكاة سيناريوهات افتراضية لتأثير تعديل مقترح على المنظومة القانونية."
              : "Simulate hypothetical amendment scenarios and project their legal impact."}
          </p>
        </div>

        <form onSubmit={handleSimulate} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-semibold text-slate-700">{isRtl ? "وضع المحاكاة" : "Simulation Mode"}</label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as (typeof MODES)[number])}
                className="w-full rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-sm text-slate-800 focus:border-brand-700 focus:outline-none focus:ring-1 focus:ring-brand-700"
              >
                {MODES.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            </div>
            <LawSlugField
              id="sim-target-doc"
              label={isRtl ? "اسم التشريع الهدف أو المعرّف (اختياري)" : "Target Law Name or Identifier (optional)"}
              value={targetDocSlug}
              onChange={setTargetDocSlug}
              isRtl={isRtl}
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-semibold text-slate-700">{isRtl ? "نص الاقتراح" : "Proposal Text"}</label>
            <textarea
              id="sim-proposal"
              value={proposal}
              onChange={(e) => setProposal(e.target.value)}
              rows={6}
              placeholder={isRtl ? "صف سيناريو التعديل المقترح..." : "Describe the proposed amendment scenario..."}
              className="w-full rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-sm text-slate-800 focus:border-brand-700 focus:outline-none focus:ring-1 focus:ring-brand-700"
            />
          </div>
          <button
            id="sim-submit"
            type="submit"
            disabled={loading || !proposal.trim()}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading ? (isRtl ? "جارٍ المحاكاة..." : "Simulating...") : isRtl ? "تشغيل المحاكاة" : "Run Simulation"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {result && (
          <>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              {isRtl
                ? "هذه المخرجات محاكاة افتراضية معتمدة على سيناريو الإدخال وليست حقيقة تاريخية. استخدمها كأداة دعم قرار فقط."
                : "These outputs are scenario simulations and not historical legal facts. Use them as decision-support guidance only."}
            </div>
            <ResultProvenance
              isRtl={isRtl}
              runId={result.run_id}
              traceId={explainability.trace_id}
              sourceDocSlug={resolvedTargetSlug || targetDocSlug}
            />
            <SectionCard
              title={isRtl ? "ملخص المحاكاة" : "Simulation Summary"}
              subtitle={isRtl ? "نتائج أولية لتأثير المقترح." : "High-level outcome for the proposed scenario."}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetricCard
                  label={isRtl ? "عدد الملاحظات" : "Findings Count"}
                  value={formatVerifiedNumber(summary.findings_count, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="warning"
                />
                <MetricCard
                  label={isRtl ? "درجة الجودة" : "Quality Score"}
                  value={formatVerifiedNumber(summary.quality_score, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="success"
                />
                <MetricCard
                  label={isRtl ? "القوانين المتأثرة" : "Impacted Laws"}
                  value={formatVerifiedNumber(impactedLaws.length, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="info"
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
              title={isRtl ? "الملاحظات" : "Findings"}
              subtitle={isRtl ? "تفاصيل الملاحظات الناتجة عن المحاكاة." : "Detailed findings produced by the simulation run."}
            >
              {findings.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد ملاحظات" : "No findings returned"}
                  description={isRtl ? "المحاكاة لم ترجع ملاحظات في هذا السيناريو." : "This scenario returned no findings."}
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="border-b border-border bg-surface-subtle text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3 text-start">{isRtl ? "الفئة" : "Category"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "الحدة" : "Severity"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "التشريع" : "Law"}</th>
                        <th className="px-3 py-3 text-start">{isRtl ? "التفصيل" : "Message"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {findings.slice(0, 120).map((item, idx) => (
                        <tr key={`${asString(item.category, "finding")}-${idx}`} className="align-top">
                          <td className="px-3 py-3 text-slate-700">{asString(item.category)}</td>
                          <td className="px-3 py-3">
                            <SeverityBadge value={asString(item.severity, "minor")} />
                          </td>
                          <td className="px-3 py-3 text-slate-700">{asString(item.doc_slug)}</td>
                          <td className="px-3 py-3 text-xs text-slate-600">{shortText(item.message, 150)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "القوانين المتأثرة" : "Impacted Laws"}
              subtitle={isRtl ? "القوانين المتوقّع تأثرها بالمقترح." : "Laws expected to be impacted by the proposal."}
            >
              {impactedLaws.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد قوانين متأثرة" : "No impacted laws detected"}
                  description={isRtl ? "جرّب تحديد تشريع هدف للحصول على تحليل أثر أوسع." : "Set a target law slug for deeper impact projection."}
                />
              ) : (
                <div className="flex flex-wrap gap-2">
                  {impactedLaws.map((law, idx) => (
                    <span key={`${law}-${idx}`} className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-sky-700">
                      {law}
                    </span>
                  ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "جهات المراجعة الموصى بها" : "Recommended Reviewers"}
              subtitle={isRtl ? "الأطراف التي يفضل إشراكها قبل اعتماد القرار." : "Stakeholders to involve before adopting the decision."}
            >
              {reviewers.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد توصيات" : "No reviewer recommendations"}
                  description={isRtl ? "لم يتم إرجاع جهات مراجعة لهذه المحاكاة." : "No review entities were returned for this simulation."}
                />
              ) : (
                <ul className="space-y-2">
                  {reviewers.map((reviewer, idx) => (
                    <li key={`${reviewer}-${idx}`} className="rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm text-slate-700">
                      {reviewer}
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            {Object.keys(impactReport).length > 0 && (
              <SectionCard
                title={isRtl ? "لقطة من تقرير الأثر" : "Impact Report Snapshot"}
                subtitle={isRtl ? "ملخص سريع من محرك أثر التعديل داخل المحاكاة." : "Quick summary from the embedded amendment impact engine."}
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <MetricCard
                      label={isRtl ? "إجمالي التأثيرات" : "Total Impacts"}
                      value={formatVerifiedNumber(impactSummary.total_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                    />
                    <MetricCard
                      label={isRtl ? "تأثيرات مباشرة" : "Direct"}
                      value={formatVerifiedNumber(impactSummary.direct_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                    />
                    <MetricCard
                      label={isRtl ? "تأثيرات غير مباشرة" : "Indirect"}
                      value={formatVerifiedNumber(impactSummary.indirect_impacts, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                    />
                  </div>
                </SectionCard>
            )}
          </>
        )}
      </div>
    </ProtectedRoute>
  );
}
