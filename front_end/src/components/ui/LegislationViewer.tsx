"use client";

/**
 * LegislationViewer – Panel that previews a law document.
 * Fetches real sections from NebulaGraph via /api/v1/legislation/{doc_slug}.
 * Falls back to iframe (if URL present) or a styled placeholder.
 */

import { useEffect, useState } from "react";
import { X, ScrollText, Loader2, AlertTriangle } from "lucide-react";
import type { LegislationDocumentDetail } from "@/types/api";
import { cn } from "@/lib/utils";

type DocumentLookupItem = {
  doc_slug: string;
  title_ar: string;
  title_en: string;
};

// ─── Public types ─────────────────────────────────────────────────────────────

export interface LegislationInfo {
  /** Arabic article number or label */
  articleNumber: string;
  /** Full Arabic law name */
  lawName: string;
  /** Optional direct PDF / web URL */
  url?: string;
  /** NebulaGraph doc_slug — when present, real sections are fetched */
  docSlug?: string;
  /** Optional section label that was retrieved by the model */
  focusSectionLabel?: string;
  /** Optional retrieved excerpt used in model answer */
  excerpt?: string;
  /** True when opened from chat references/resources */
  fromReference?: boolean;
}

<<<<<<< HEAD
=======
interface Section {
  section_id: string;
  section_label: string;
  normalized_text: string;
}

interface DocumentDetail {
  doc_slug: string;
  doc_id: string;
  title_ar: string;
  title_en: string;
  sections: Section[];
}

function normalizeLookupText(value: string): string {
  return value
    .toLowerCase()
    .replace(/[\u064B-\u0652]/g, "")
    .replace(/[\u0640]/g, "")
    .replace(/[\u061F\u060C،؛,:.\-_/()\[\]{}"'`]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function resolveDocSlugByLawName(items: DocumentLookupItem[], lawName: string): string | null {
  const target = normalizeLookupText(lawName);
  if (!target) return null;

  const exact = items.find((item) => normalizeLookupText(item.title_ar) === target);
  if (exact) return exact.doc_slug;

  const contains = items.find((item) => {
    const ar = normalizeLookupText(item.title_ar);
    const en = normalizeLookupText(item.title_en);
    return ar.includes(target) || target.includes(ar) || en.includes(target);
  });

  return contains?.doc_slug ?? null;
}

>>>>>>> origin/khaled
// ─── Component ────────────────────────────────────────────────────────────────

interface Props {
  legislation: LegislationInfo;
  onClose: () => void;
  isRtl?: boolean;
}

export default function LegislationViewer({
  legislation,
  onClose,
  isRtl = false,
}: Props) {
  const [detail, setDetail] = useState<LegislationDocumentDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const displayedSections = (() => {
    if (!detail) return [] as Section[];
    if (!legislation.fromReference) return detail.sections;

    const focusLabel = (legislation.focusSectionLabel || legislation.articleNumber || "").trim().toLowerCase();
    if (focusLabel) {
      const byLabel = detail.sections.filter(
        (section) => String(section.section_label || "").trim().toLowerCase() === focusLabel,
      );
      if (byLabel.length > 0) return byLabel;
    }

    const excerpt = (legislation.excerpt || "").trim();
    if (excerpt) {
      const snippet = excerpt.slice(0, 64).toLowerCase();
      const byExcerpt = detail.sections.filter((section) =>
        String(section.normalized_text || "").toLowerCase().includes(snippet),
      );
      if (byExcerpt.length > 0) return byExcerpt;

      return [
        {
          section_id: `${detail.doc_slug}-retrieved-excerpt`,
          section_label: legislation.focusSectionLabel || "retrieved_excerpt",
          normalized_text: excerpt,
        },
      ];
    }

    return detail.sections.slice(0, 3);
  })();

  useEffect(() => {
    setLoading(true);
    setError(null);
    void (async () => {
      try {
        let targetDocSlug = legislation.docSlug;

        if (!targetDocSlug) {
          const listRes = await fetch("/api/v1/legislation");
          if (!listRes.ok) throw new Error(`HTTP ${listRes.status}`);
          const items = (await listRes.json()) as DocumentLookupItem[];
          targetDocSlug = resolveDocSlugByLawName(items, legislation.lawName) ?? undefined;
        }

        if (!targetDocSlug) {
          setDetail(null);
          return;
        }

        const res = await fetch(`/api/v1/legislation/${encodeURIComponent(targetDocSlug)}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: LegislationDocumentDetail = await res.json();
        setDetail(data);
      } catch {
        setError(isRtl ? "تعذّر تحميل بيانات القانون." : "Failed to load document data.");
      } finally {
        setLoading(false);
      }
    })();
  }, [legislation.docSlug, legislation.lawName, isRtl]);

  const titleAr = detail?.title_ar || legislation.lawName;
  const bannerAr = `يعرض الآن: ${titleAr}`;
  const bannerEn = `Viewing: ${detail?.title_en || legislation.lawName}`;

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      className="flex h-full flex-col overflow-hidden rounded-xl bg-[#FAFAF7]"
      style={{ border: "2px solid #D2B48C" }}
    >
      {/* ── Panel header ──────────────────────────────────────────────── */}
      <div
        className="flex shrink-0 items-center gap-2 px-4 py-3"
        style={{ borderBottom: "1px solid #D2B48C", background: "#FAF3E8" }}
      >
        <ScrollText
          className="h-4 w-4 shrink-0"
          style={{ color: "#8B6914" }}
          aria-hidden="true"
        />
        <p className="flex-1 truncate text-xs font-semibold text-stone-700">
          {isRtl ? bannerAr : bannerEn}
        </p>
        <button
          onClick={onClose}
          aria-label={isRtl ? "إغلاق عارض المستند" : "Close document viewer"}
          className="shrink-0 rounded-md p-1.5 transition-colors hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-300"
          style={{ color: "#C41E3A" }}
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* ── Title banner ───────────────────────────────────────────────── */}
      <div
        className="shrink-0 px-4 py-2 text-xs font-bold"
        style={{ background: "#F5E6D3", color: "#7A4F1D", borderBottom: "1px solid #E8C99A" }}
      >
        {isRtl ? titleAr : (detail?.title_en || legislation.lawName)}
      </div>

      {/* ── Content area ───────────────────────────────────────────────── */}
      <div className="flex-1 overflow-auto bg-[#F8F5F0]">
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-stone-500 text-sm">
            <Loader2 className="h-5 w-5 animate-spin" />
            {isRtl ? "جارٍ تحميل القانون..." : "Loading document..."}
          </div>
        ) : error ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-red-600 text-sm p-6 text-center">
            <AlertTriangle className="h-6 w-6" />
            <p>{error}</p>
            {legislation.url && (
              <a
                href={legislation.url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-2 text-xs underline text-stone-500"
              >
                {isRtl ? "فتح المصدر الرسمي" : "Open official source"}
              </a>
            )}
          </div>
        ) : detail && detail.sections.length > 0 ? (
          <RealDocumentContent detail={detail} sections={displayedSections} isRtl={isRtl} fromReference={Boolean(legislation.fromReference)} />
        ) : legislation.url ? (
          <iframe
            src={legislation.url}
            title={isRtl ? bannerAr : bannerEn}
            className="h-full w-full border-0"
            sandbox="allow-same-origin allow-scripts"
          />
        ) : (
          <div className="flex h-full flex-col items-center justify-center text-stone-400 text-sm p-6 text-center gap-2">
            <ScrollText className="h-8 w-8 opacity-30" />
            <p>
              {isRtl
                ? "لا توجد بيانات مفصّلة لهذا القانون حالياً. يمكنك الاطلاع على الملخص أعلاه."
                : "No detailed sections available yet for this document."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Real document content ────────────────────────────────────────────────────

function RealDocumentContent({
  detail,
  sections,
  isRtl,
  fromReference,
}: {
<<<<<<< HEAD
  detail: LegislationDocumentDetail;
=======
  detail: DocumentDetail;
  sections: Section[];
>>>>>>> origin/khaled
  isRtl: boolean;
  fromReference: boolean;
}) {
  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      className="p-4 space-y-4"
    >
      {/* Official header */}
      <div className="rounded-lg bg-white p-4 shadow-sm" style={{ border: "1px solid #E8C99A" }}>
        <p className="mb-1 text-center text-[9px] uppercase tracking-widest text-stone-400">
          {isRtl
            ? "المملكة الأردنية الهاشمية – ديوان التشريع والرأي"
            : "Hashemite Kingdom of Jordan – Legislation Bureau"}
        </p>
        <div className="my-2" style={{ borderTop: "1px solid #D2B48C" }} />
        <p className="text-center text-sm font-bold text-stone-800 font-arabic">
          {detail.title_ar || detail.title_en}
        </p>
        {detail.title_en && detail.title_ar && (
          <p className="text-center text-xs text-stone-500 mt-1">{detail.title_en}</p>
        )}
        <div className="my-2" style={{ borderTop: "1px solid #D2B48C" }} />
        <p className="text-center text-[9px] text-stone-400">
          {fromReference
            ? (isRtl ? `عرض المقاطع المستخدمة في الإجابة (${sections.length})` : `Showing retrieved section(s) used in answer (${sections.length})`)
            : (isRtl ? `${detail.sections.length} قسم في قاعدة البيانات` : `${detail.sections.length} section(s) in database`)}
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        <MetaChip
          label={isRtl ? "النوع" : "Type"}
          value={detail.doc_type || "—"}
        />
        <MetaChip
          label={isRtl ? "الرقم / السنة" : "Number / Year"}
          value={[detail.doc_number, detail.issue_year].filter(Boolean).join(" / ") || "—"}
        />
        <MetaChip
          label={isRtl ? "الحالة" : "Status"}
          value={detail.status_normalized || "—"}
        />
      </div>

      {/* Sections */}
      {sections.map((section) => (
        <div
          key={section.section_id}
          className="rounded-lg bg-white p-4 shadow-sm"
          style={{ border: "1px solid #E8C99A" }}
        >
          {section.section_label && section.section_label !== "summary" && (
            <p className="mb-2 text-xs font-bold text-stone-600 uppercase tracking-wide">
              {section.section_label}
            </p>
          )}
          <div className="mb-3 flex flex-wrap gap-2 text-[11px] text-stone-500">
            {section.section_type ? <span>{section.section_type}</span> : null}
            {section.section_number ? <span>{section.section_number}</span> : null}
          </div>
          <p
            className={cn(
              "text-sm leading-relaxed text-slate-700",
              isRtl && "font-arabic text-right"
            )}
            style={{ whiteSpace: "pre-wrap" }}
          >
            {section.raw_text || section.normalized_text}
          </p>
        </div>
      ))}
    </div>
  );
}

function MetaChip({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-white px-3 py-2 shadow-sm" style={{ border: "1px solid #E8C99A" }}>
      <p className="text-[10px] uppercase tracking-widest text-stone-400">{label}</p>
      <p className="mt-1 text-sm font-semibold text-stone-700">{value}</p>
    </div>
  );
}
