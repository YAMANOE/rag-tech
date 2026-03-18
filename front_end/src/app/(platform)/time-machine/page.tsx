"use client";

import { useMemo, useState } from "react";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { v2Api } from "@/lib/api";
import { EmptyState, MetricCard, SectionCard, StatusBadge } from "@/components/legal-intelligence/ResultBlocks";
import LawSlugField from "@/components/legal-intelligence/LawSlugField";
import ResultProvenance from "@/components/legal-intelligence/ResultProvenance";
import LawSummaryCard from "@/components/legal-intelligence/LawSummaryCard";
import VerificationBadge from "@/components/legal-intelligence/VerificationBadge";
import {
  asArray,
  asRecord,
  asString,
  formatIsoDate,
  formatVerifiedNumber,
  shortText,
} from "@/lib/legalIntelligence";
import { pushRecentLaw, resolveLawInput } from "@/lib/legislationSearch";

export default function TimeMachinePage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";

  const [docSlug, setDocSlug] = useState("");
  const [loading, setLoading] = useState(false);
  const [timeline, setTimeline] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [resolvedDocSlug, setResolvedDocSlug] = useState("");
  const [eventTypeFilter, setEventTypeFilter] = useState("all");
  const [relationFilter, setRelationFilter] = useState("all");
  const [fromVersionId, setFromVersionId] = useState("");
  const [toVersionId, setToVersionId] = useState("");
  const [diffLoading, setDiffLoading] = useState(false);
  const [diffPayload, setDiffPayload] = useState<Record<string, unknown> | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docSlug.trim()) return;
    setLoading(true);
    setError("");
    setTimeline(null);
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
      const res = await v2Api.timeMachine.timeline(resolved);
      const payload = Array.isArray(res.data)
        ? ((res.data[0] ?? {}) as Record<string, unknown>)
        : (res.data as Record<string, unknown>);
      setTimeline(payload);
    } catch (err) {
      setError(isRtl ? "فشل في جلب الجدول الزمني" : "Failed to fetch timeline");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const versions = useMemo(() => asArray<Record<string, unknown>>(timeline?.versions), [timeline]);
  const events = useMemo(() => asArray<Record<string, unknown>>(timeline?.events), [timeline]);
  const relatedLaws = useMemo(() => asArray<Record<string, unknown>>(timeline?.related_laws), [timeline]);
  const summary = useMemo(() => asRecord(timeline?.summary), [timeline]);
  const diagnostics = useMemo(() => asRecord(timeline?.diagnostics), [timeline]);
  const diffSummary = useMemo(() => asRecord(diffPayload?.change_summary), [diffPayload]);
  const diffDiagnostics = useMemo(() => asRecord(diffPayload?.diagnostics), [diffPayload]);
  const articleChanges = useMemo(() => asArray<Record<string, unknown>>(diffPayload?.article_changes), [diffPayload]);
  const currentVersion = useMemo(
    () => versions.find((version) => String(version.is_current).toLowerCase() === "true"),
    [versions]
  );
  const eventTypes = useMemo(
    () => Array.from(new Set(events.map((row) => asString(row.event_type, "")).filter(Boolean))),
    [events]
  );
  const relationTypes = useMemo(
    () => Array.from(new Set(events.map((row) => asString(row.relationship_to_main, "")).filter(Boolean))),
    [events]
  );
  const filteredEvents = useMemo(
    () =>
      events.filter((row) => {
        const byType = eventTypeFilter === "all" || asString(row.event_type, "") === eventTypeFilter;
        const byRelation = relationFilter === "all" || asString(row.relationship_to_main, "") === relationFilter;
        return byType && byRelation;
      }),
    [events, eventTypeFilter, relationFilter]
  );

  const handleDiff = async () => {
    if (!resolvedDocSlug || !fromVersionId || !toVersionId) return;
    setDiffLoading(true);
    try {
      const res = await v2Api.timeMachine.diff({
        doc_slug: resolvedDocSlug,
        from_version: fromVersionId,
        to_version: toVersionId,
      });
      setDiffPayload(asRecord(res.data));
    } catch (err) {
      setError(isRtl ? "فشل في مقارنة الإصدارات على مستوى المواد" : "Failed to compute article-level version diff");
      console.error(err);
    } finally {
      setDiffLoading(false);
    }
  };

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "آلة الزمن — التشريعات" : "Time Machine — Law Versions"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "استعرض الجدول الزمني لإصدارات القانون وقارن بينها."
              : "Browse the timeline of law versions and compare legal evolution."}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 rounded-2xl border border-border bg-surface p-6 shadow-card">
          <LawSlugField
            id="tm-doc-slug"
            label={isRtl ? "اسم التشريع أو المعرّف" : "Law Name or Identifier"}
            value={docSlug}
            onChange={setDocSlug}
            isRtl={isRtl}
            placeholderAr="اختر تشريعاً من القائمة أو اكتب slug"
            placeholderEn="Select a law from real data or type slug"
          />
          <button
            id="tm-submit"
            type="submit"
            disabled={loading || !docSlug.trim()}
            className="rounded-lg bg-brand-700 px-6 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"
          >
            {loading ? (isRtl ? "جارٍ الجلب..." : "Loading...") : isRtl ? "عرض الجدول الزمني" : "Show Timeline"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

        {timeline && (
          <>
            <ResultProvenance
              isRtl={isRtl}
              traceId={asRecord(timeline.explainability).trace_id}
              sourceDocSlug={timeline.doc_slug || resolvedDocSlug}
              verification="verified"
              sourceRefs={relatedLaws.slice(0, 5).map((row) => ({
                law: asString(row.title_ar, asString(row.doc_slug, "—")),
                relation: asArray<string>(row.relation_types).join(", "),
              }))}
            />
            <LawSummaryCard
              isRtl={isRtl}
              locale={locale}
              title={timeline.title_ar || timeline.title_en}
              docSlug={timeline.doc_slug || resolvedDocSlug}
              issuanceDate={summary.law_issuance_date}
              effectiveStatus={summary.effective_status}
              versionCount={summary.version_count ?? versions.length}
              relatedLawsCount={summary.related_laws_count ?? relatedLaws.length}
              verification="verified"
            />
            <SectionCard
              title={isRtl ? "ملخص التشريع" : "Law Snapshot"}
              subtitle={asString(timeline.title_ar, asString(timeline.title_en, asString(timeline.doc_slug, "")))}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label={isRtl ? "عدد الإصدارات" : "Versions"}
                  value={formatVerifiedNumber(summary.version_count ?? versions.length, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                  tone="info"
                />
                <MetricCard
                  label={isRtl ? "الأحداث التشريعية المسجلة" : "Recorded Legal Events"}
                  value={formatVerifiedNumber(summary.recorded_legal_event_count ?? events.length, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "الإصدار الحالي" : "Current Version"}
                  value={asString(currentVersion?.version_number, "—")}
                  hint={asString(currentVersion?.version_type, "")}
                  tone="success"
                />
                <MetricCard
                  label={isRtl ? "إصدار القانون/النشر" : "Law Issuance"}
                  value={asString(formatIsoDate(summary.law_issuance_date, locale), "—")}
                />
                <MetricCard
                  label={isRtl ? "قوانين مرتبطة" : "Related Laws"}
                  value={formatVerifiedNumber(summary.related_laws_count ?? relatedLaws.length, locale, isRtl ? "لا توجد بيانات موثقة" : "No verified data")}
                />
                <MetricCard
                  label={isRtl ? "حالة النفاذ" : "Effective Status"}
                  value={asString(summary.effective_status, "unclear")}
                />
              </div>
            </SectionCard>

            {asArray<string>(diagnostics.missing_data).length > 0 ? (
              <SectionCard
                title={isRtl ? "تشخيص البيانات الناقصة" : "Missing Data Diagnostics"}
                subtitle={isRtl ? "ما الذي ينقص في البيانات الفعلية لهذا القانون." : "Exactly what real data is missing for this law."}
              >
                <ul className="space-y-2 text-sm text-slate-700">
                  {asArray<string>(diagnostics.missing_data).map((item, idx) => (
                    <li key={`${item}-${idx}`} className="rounded-lg border border-border bg-surface-subtle px-3 py-2">
                      {item}
                    </li>
                  ))}
                </ul>
              </SectionCard>
            ) : null}

            <SectionCard
              title={isRtl ? "إصدارات القانون" : "Law Versions"}
              subtitle={isRtl ? "كل إصدار مع فترة النفاذ." : "Every version with its effective period."}
            >
              {versions.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد إصدارات متاحة" : "No versions found"}
                  description={
                    isRtl
                      ? "تحقق من `doc_slug` أو من توفر الإصدارات في قاعدة البيانات."
                      : "Check the law title/identifier or ensure versions exist in real data."
                  }
                />
              ) : (
                <div className="space-y-3">
                  {versions.map((version, idx) => (
                    <article
                      key={`${asString(version.version_id, "v")}-${idx}`}
                      className="rounded-xl border border-border bg-surface-subtle p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-semibold text-slate-900">
                            {isRtl ? "الإصدار" : "Version"} {asString(version.version_number, String(idx + 1))}
                          </h3>
                          <p className="mt-1 text-xs text-slate-600">{asString(version.version_type, isRtl ? "غير محدد" : "Unspecified")}</p>
                        </div>
                        {String(version.is_current).toLowerCase() === "true" ? (
                          <StatusBadge value={isRtl ? "الحالي" : "Current"} />
                        ) : null}
                      </div>
                      <div className="mt-3 grid grid-cols-1 gap-2 text-xs text-slate-600 sm:grid-cols-2">
                        <p>
                          <span className="font-semibold text-slate-700">{isRtl ? "من" : "From"}: </span>
                          {formatIsoDate(version.effective_from, locale)}
                        </p>
                        <p>
                          <span className="font-semibold text-slate-700">{isRtl ? "إلى" : "To"}: </span>
                          {formatIsoDate(version.effective_to, locale)}
                        </p>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "سلسلة الأحداث القانونية (زمنيًا)" : "Chronological Legislative Event Chain"}
              subtitle={
                isRtl
                  ? "تاريخ الحدث، نوعه، القانون المتأثر، ووصف مختصر للعلاقة القانونية."
                  : "Date, event type, affected law, and a short legal relation description."
              }
            >
              <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">{isRtl ? "تصفية حسب نوع الحدث" : "Filter by Event Type"}</label>
                  <select
                    value={eventTypeFilter}
                    onChange={(e) => setEventTypeFilter(e.target.value)}
                    className="w-full rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm"
                  >
                    <option value="all">{isRtl ? "الكل" : "All"}</option>
                    {eventTypes.map((value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">{isRtl ? "تصفية حسب نوع العلاقة" : "Filter by Relation Type"}</label>
                  <select
                    value={relationFilter}
                    onChange={(e) => setRelationFilter(e.target.value)}
                    className="w-full rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm"
                  >
                    <option value="all">{isRtl ? "الكل" : "All"}</option>
                    {relationTypes.map((value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {events.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد أحداث" : "No events available"}
                  description={isRtl ? "لم يتم تسجيل أحداث على هذا التشريع." : "No timeline events were recorded for this law."}
                />
              ) : (
                <div className="space-y-2">
                  {filteredEvents.slice(0, 200).map((event, idx) => (
                    <div
                      key={`${asString(event.event_type, "event")}-${idx}-${asString(event.affected_doc_slug, "")}`}
                      className="grid grid-cols-1 gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm sm:grid-cols-[210px_1fr]"
                    >
                      <p className="font-medium text-slate-700">
                        #{asString(event.sequence, String(idx + 1))} · {formatIsoDate(event.event_date, locale)}
                      </p>
                      <div>
                        <p className="font-semibold text-slate-800">{asString(event.event_label, asString(event.event_type, isRtl ? "حدث" : "Event"))}</p>
                        <p className="text-xs text-slate-600">
                          {isRtl ? "القانون المتأثر" : "Affected Law"}: {asString(event.affected_doc_title_ar, asString(event.affected_doc_slug, "—"))}
                        </p>
                        <p className="text-xs text-slate-500">
                          {isRtl ? "العلاقة" : "Relation"}: {asString(event.relationship_to_main, "—")}
                        </p>
                        <p className="text-xs text-slate-500">
                          {shortText(asString(event.description, ""), 180)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "تفاصيل القوانين المرتبطة" : "Related Laws Details"}
              subtitle={
                isRtl
                  ? "جميع القوانين المرتبطة المتوفرة في البيانات، مع أنواع الروابط القانونية."
                  : "All related laws found in data, with the legal relationship types."
              }
            >
              {relatedLaws.length === 0 ? (
                <EmptyState
                  title={isRtl ? "لا توجد قوانين مرتبطة" : "No related laws"}
                  description={isRtl ? "لم يتم العثور على علاقات تشريعية مرتبطة." : "No linked legislative relationships were found."}
                />
              ) : (
                <div className="space-y-2">
                  {relatedLaws.map((row, idx) => (
                    <div key={`${asString(row.doc_slug, "law")}-${idx}`} className="rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm">
                      <p className="font-semibold text-slate-800">{asString(row.title_ar, asString(row.doc_slug, "—"))}</p>
                      <p className="text-xs text-slate-600">{asString(row.title_en, "—")}</p>
                      <p className="mt-1 text-xs text-slate-600">
                        {isRtl ? "أنواع العلاقة" : "Relation Types"}: {asArray<string>(row.relation_types).join(", ") || "—"}
                      </p>
                      <p className="text-xs text-slate-500">
                        {isRtl ? "أول تاريخ معروف" : "First Known Date"}: {formatIsoDate(row.first_known_date, locale)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>

            <SectionCard
              title={isRtl ? "تتبع تغيّر المواد بين إصدارين" : "Article-Level Change Tracking"}
              subtitle={isRtl ? "مقارنة الإصدارات على مستوى المادة/القسم." : "Compare versions at article/section level."}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <select
                  value={fromVersionId}
                  onChange={(e) => setFromVersionId(e.target.value)}
                  className="rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm"
                >
                  <option value="">{isRtl ? "اختر الإصدار الأقدم" : "Select older version"}</option>
                  {versions.map((row) => (
                    <option key={asString(row.version_id)} value={asString(row.version_id)}>
                      {asString(row.version_number, asString(row.version_id))}
                    </option>
                  ))}
                </select>
                <select
                  value={toVersionId}
                  onChange={(e) => setToVersionId(e.target.value)}
                  className="rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm"
                >
                  <option value="">{isRtl ? "اختر الإصدار الأحدث" : "Select newer version"}</option>
                  {versions.map((row) => (
                    <option key={asString(row.version_id)} value={asString(row.version_id)}>
                      {asString(row.version_number, asString(row.version_id))}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={handleDiff}
                  disabled={diffLoading || !fromVersionId || !toVersionId}
                  className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                >
                  {diffLoading ? (isRtl ? "جارٍ التحليل..." : "Analyzing...") : isRtl ? "مقارنة المواد" : "Compare Articles"}
                </button>
              </div>

              {diffPayload ? (
                <div className="mt-4 space-y-3">
                  <div className="flex items-center gap-2">
                    <VerificationBadge level={articleChanges.length > 0 ? "verified" : "unavailable"} isRtl={isRtl} />
                    <span className="text-xs text-slate-600">
                      {isRtl ? "التحليل مبني على نصوص المواد الفعلية." : "Computed directly from real section records."}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <MetricCard label={isRtl ? "إجمالي التغييرات" : "Total Changes"} value={formatVerifiedNumber(diffSummary.total_article_changes, locale, "0")} />
                    <MetricCard label={isRtl ? "مواد مضافة" : "Added"} value={formatVerifiedNumber(diffSummary.added_articles, locale, "0")} tone="success" />
                    <MetricCard label={isRtl ? "مواد معدلة/محذوفة" : "Modified/Removed"} value={formatVerifiedNumber((Number(diffSummary.modified_articles || 0) + Number(diffSummary.removed_articles || 0)), locale, "0")} tone="warning" />
                  </div>
                  {asArray<string>(diffDiagnostics.missing_data).length > 0 ? (
                    <ul className="space-y-2 text-xs text-slate-600">
                      {asArray<string>(diffDiagnostics.missing_data).map((item, idx) => (
                        <li key={`${item}-${idx}`} className="rounded-md border border-border bg-surface-subtle px-3 py-2">
                          {item}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {articleChanges.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="min-w-full text-sm">
                        <thead className="border-b border-border bg-surface-subtle text-xs uppercase tracking-wide text-slate-500">
                          <tr>
                            <th className="px-3 py-2 text-start">{isRtl ? "المادة/القسم" : "Article/Section"}</th>
                            <th className="px-3 py-2 text-start">{isRtl ? "نوع التغيير" : "Change Type"}</th>
                            <th className="px-3 py-2 text-start">{isRtl ? "قبل" : "Before"}</th>
                            <th className="px-3 py-2 text-start">{isRtl ? "بعد" : "After"}</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {articleChanges.map((row, idx) => (
                            <tr key={`${asString(row.section_key)}-${idx}`} className="align-top">
                              <td className="px-3 py-2">
                                <p className="font-semibold text-slate-800">{asString(row.section_label, asString(row.section_key, "—"))}</p>
                              </td>
                              <td className="px-3 py-2">{asString(row.change_type, "modified")}</td>
                              <td className="px-3 py-2 text-xs text-slate-600">{shortText(asString(row.before_excerpt, ""), 180)}</td>
                              <td className="px-3 py-2 text-xs text-slate-600">{shortText(asString(row.after_excerpt, ""), 180)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <EmptyState
                      title={isRtl ? "لا توجد تغييرات مواد" : "No article-level changes"}
                      description={isRtl ? "لم يتم اكتشاف فروق مواد بين الإصدارين المحددين." : "No article-level differences were found between selected versions."}
                    />
                  )}
                </div>
              ) : null}
            </SectionCard>
          </>
        )}
      </div>
    </ProtectedRoute>
  );
}
