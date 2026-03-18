"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { X, ScrollText, Loader2, AlertTriangle } from "lucide-react";

import type { LegislationDocumentDetail, LegislationSection } from "@/types/api";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";

type DocumentLookupItem = {
  doc_slug: string;
  title_ar: string;
  title_en: string;
};

type LegislationTypeKey = "law" | "regulation" | "instructions" | "agreement" | "other";

export interface LegislationInfo {
  articleNumber: string;
  lawName: string;
  url?: string;
  docSlug?: string;
  focusSectionLabel?: string;
  excerpt?: string;
  fromReference?: boolean;
}

function cleanText(value: unknown): string {
  return String(value ?? "").trim();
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

function normalizeDocNumber(value: unknown): string {
  const token = cleanText(value);
  if (!token) return "";
  if (token === "0" || token === "00" || token === "000" || token === "0000") return "";
  if (["unknown", "null", "none", "n/a"].includes(token.toLowerCase())) return "";
  return token;
}

function normalizeIssueYear(value: unknown): string {
  const token = cleanText(value);
  if (!token) return "";
  if (!/^\d{4}$/.test(token)) return "";
  if (token === "0000") return "";
  return token;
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

function inferTypeKey(detail: LegislationDocumentDetail): LegislationTypeKey {
  const explicit = cleanText(detail.doc_type_key).toLowerCase();
  if (explicit === "law" || explicit === "regulation" || explicit === "instructions" || explicit === "agreement") {
    return explicit;
  }
  const lookup = `${cleanText(detail.doc_type)} ${cleanText(detail.title_ar)} ${cleanText(detail.doc_slug)}`.toLowerCase();
  if (lookup.includes("law") || lookup.includes("قانون") || lookup.startsWith("law-")) return "law";
  if (lookup.includes("regulation") || lookup.includes("نظام") || lookup.startsWith("regulation-")) return "regulation";
  if (lookup.includes("instruction") || lookup.includes("تعليم") || lookup.startsWith("instructions-")) return "instructions";
  if (lookup.includes("agreement") || lookup.includes("اتفاق") || lookup.startsWith("agreement-")) return "agreement";
  return "other";
}

function localizeTypeValue(type: LegislationTypeKey, isRtl: boolean): string {
  const ar: Record<LegislationTypeKey, string> = {
    law: "قانون",
    regulation: "نظام",
    instructions: "تعليمات",
    agreement: "اتفاقية",
    other: "غير معروف",
  };
  const en: Record<LegislationTypeKey, string> = {
    law: "Law",
    regulation: "Regulation",
    instructions: "Instructions",
    agreement: "Agreement",
    other: "Unknown",
  };
  return isRtl ? ar[type] : en[type];
}

function localizeStatus(status: unknown, isRtl: boolean): string {
  const key = cleanText(status).toLowerCase();
  const mapAr: Record<string, string> = {
    active: "ساري",
    superseded: "معدل/مستبدل",
    draft: "مسودة",
    repealed: "ملغى",
    unknown: "غير معروف",
  };
  if (isRtl) return mapAr[key] ?? (key ? "غير معروف" : "غير متوفر");
  return key || "Unavailable";
}

function formatDate(value: unknown, isRtl: boolean): string {
  const token = cleanText(value);
  if (!token) return isRtl ? "غير متوفر" : "Unavailable";
  const d = new Date(token);
  if (Number.isNaN(d.getTime())) return token;
  return d.toLocaleDateString(isRtl ? "ar-JO" : "en-US");
}

function resolveReference(detail: LegislationDocumentDetail, typeKey: LegislationTypeKey, isRtl: boolean): { label: string; value: string } {
  let number = normalizeDocNumber(detail.doc_number);
  let year = normalizeIssueYear(detail.issue_year);

  if (number && year && /^\d{4}$/.test(number) && /^\d{1,3}$/.test(year)) {
    const temp = number;
    number = year;
    year = temp;
  }

  const title = cleanText(detail.title_ar);
  const fromTitle = title.match(/رقم\s*([0-9]{1,4})\s*لسنة\s*([0-9]{4})/);
  if (!number && fromTitle && fromTitle[1] !== "0") number = fromTitle[1];
  if (!year && fromTitle) year = fromTitle[2];

  const isApplicable = detail.number_applicable ?? (typeKey === "law" || typeKey === "regulation" || typeKey === "instructions");
  if (isApplicable) {
    if (number && year) {
      return {
        label: isRtl ? "رقم التشريع" : "Legislation Number",
        value: isRtl ? `رقم ${number} لسنة ${year}` : `${number}/${year}`,
      };
    }
    if (number) {
      return {
        label: isRtl ? "رقم التشريع" : "Legislation Number",
        value: isRtl ? `رقم ${number}` : number,
      };
    }
    return {
      label: isRtl ? "رقم التشريع" : "Legislation Number",
      value: isRtl ? "غير متوفر" : "Unavailable",
    };
  }

  const officialRef = cleanText(detail.official_reference);
  if (officialRef) {
    return {
      label: isRtl ? "المرجع الرسمي" : "Official Reference",
      value: officialRef,
    };
  }
  if (number && year) {
    return {
      label: isRtl ? "المرجع الرسمي" : "Official Reference",
      value: `${number}/${year}`,
    };
  }
  if (number) {
    return {
      label: isRtl ? "المرجع الرسمي" : "Official Reference",
      value: number,
    };
  }
  return {
    label: isRtl ? "المرجع الرسمي" : "Official Reference",
    value: isRtl ? "غير منطبق" : "Not Applicable",
  };
}

function dedupeSections(sections: LegislationSection[], detail: LegislationDocumentDetail, fromReference: boolean): LegislationSection[] {
  if (!sections.length) return sections;
  const titleNorm = normalizeLookupText(detail.title_ar || detail.title_en || "");
  const seen = new Set<string>();
  const result: LegislationSection[] = [];

  for (const section of sections) {
    const label = cleanText(section.section_label).toLowerCase();
    const text = cleanText(section.raw_text || section.normalized_text);
    if (!text) continue;

    if (!fromReference && sections.length > 1 && (label === "summary" || label.includes("metadata"))) {
      continue;
    }

    const norm = normalizeLookupText(text).slice(0, 500);
    if (!norm || norm === titleNorm) continue;
    if (seen.has(norm)) continue;
    seen.add(norm);
    result.push(section);
  }

  return result.length > 0 ? result : sections.slice(0, 1);
}

interface Props {
  legislation: LegislationInfo;
  onClose: () => void;
  isRtl?: boolean;
}

export default function LegislationViewer({ legislation, onClose, isRtl = false }: Props) {
  const [detail, setDetail] = useState<LegislationDocumentDetail | null>(null);
  const [resolvedDocSlug, setResolvedDocSlug] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  const displayedSections = useMemo(() => {
    if (!detail) return [] as LegislationSection[];
    let sections = detail.sections;
    if (legislation.fromReference) {
      const focusLabel = cleanText(legislation.focusSectionLabel || legislation.articleNumber).toLowerCase();
      if (focusLabel) {
        const byLabel = sections.filter((section) => cleanText(section.section_label).toLowerCase() === focusLabel);
        if (byLabel.length > 0) sections = byLabel;
      }
      const excerpt = cleanText(legislation.excerpt);
      if (excerpt) {
        const snippet = excerpt.slice(0, 70).toLowerCase();
        const byExcerpt = sections.filter((section) => cleanText(section.normalized_text).toLowerCase().includes(snippet));
        if (byExcerpt.length > 0) sections = byExcerpt;
      }
    }
    return dedupeSections(sections, detail, Boolean(legislation.fromReference));
  }, [detail, legislation.articleNumber, legislation.excerpt, legislation.focusSectionLabel, legislation.fromReference]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    void (async () => {
      try {
        let targetDocSlug = legislation.docSlug;
        if (!targetDocSlug) {
          const listRes = await api.legislation.list();
          const items = Array.isArray(listRes.data) ? (listRes.data as DocumentLookupItem[]) : [];
          targetDocSlug = resolveDocSlugByLawName(items, legislation.lawName) ?? undefined;
        }
        if (!targetDocSlug) {
          setResolvedDocSlug("");
          setDetail(null);
          setError(isRtl ? "تعذّر تحديد معرّف التشريع لفتح التفاصيل." : "Unable to resolve a legislation identifier.");
          return;
        }
        setResolvedDocSlug(targetDocSlug);
        const res = await api.legislation.detail(targetDocSlug);
        setDetail(res.data as LegislationDocumentDetail);
      } catch {
        setDetail(null);
        setError(isRtl ? "تعذّر تحميل البيانات القانونية." : "Failed to load legal detail.");
      } finally {
        setLoading(false);
      }
    })();
  }, [isRtl, legislation.docSlug, legislation.lawName, reloadToken]);

  const titleAr = detail?.title_ar || legislation.lawName;
  const titleEn = cleanText(detail?.title_en || "");

  return (
    <div dir={isRtl ? "rtl" : "ltr"} className="flex h-full flex-col overflow-hidden bg-[#FAFAF7]" style={{ border: "2px solid #D2B48C" }}>
      <div className="flex shrink-0 items-center gap-2 border-b border-[#D2B48C] bg-[#FAF3E8] px-4 py-3">
        <ScrollText className="h-4 w-4 shrink-0 text-[#8B6914]" aria-hidden="true" />
        <p className="flex-1 truncate text-xs font-semibold text-stone-700">
          {isRtl ? `قارئ التشريع: ${titleAr}` : `Legislation Reader: ${titleEn || titleAr}`}
        </p>
        <button
          onClick={onClose}
          aria-label={isRtl ? "إغلاق عارض المستند" : "Close document viewer"}
          className="shrink-0 rounded-md p-1.5 text-[#C41E3A] transition-colors hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-300"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 overflow-auto bg-[#F8F5F0]">
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-sm text-stone-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            {isRtl ? "جارٍ تحميل القانون..." : "Loading document..."}
          </div>
        ) : error ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
            <AlertTriangle className="h-6 w-6 text-red-600" />
            <p className="text-sm font-semibold text-red-700">{isRtl ? "تعذّر تحميل البيانات القانونية" : "Could not load legal details"}</p>
            <p className="max-w-md text-xs text-red-600">{error}</p>
            <div className="mt-2 flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                onClick={() => setReloadToken((v) => v + 1)}
                className="rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
              >
                {isRtl ? "إعادة المحاولة" : "Retry"}
              </button>
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                {isRtl ? "إغلاق" : "Close"}
              </button>
              {resolvedDocSlug ? (
                <Link
                  href={`/api/v1/legislation/${encodeURIComponent(resolvedDocSlug)}`}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {isRtl ? "فتح المصدر الكامل" : "Open full source"}
                </Link>
              ) : null}
            </div>
          </div>
        ) : detail ? (
          <RealDocumentContent detail={detail} sections={displayedSections} isRtl={isRtl} fromReference={Boolean(legislation.fromReference)} />
        ) : legislation.url ? (
          <iframe
            src={legislation.url}
            title={isRtl ? titleAr : titleEn || titleAr}
            className="h-full w-full border-0"
            sandbox="allow-same-origin allow-scripts"
          />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-sm text-stone-400">
            <ScrollText className="h-8 w-8 opacity-30" />
            <p>{isRtl ? "لا توجد بيانات مفصّلة لهذا التشريع حالياً." : "No detailed sections are available."}</p>
          </div>
        )}
      </div>
    </div>
  );
}

function RealDocumentContent({
  detail,
  sections,
  isRtl,
  fromReference,
}: {
  detail: LegislationDocumentDetail;
  sections: LegislationSection[];
  isRtl: boolean;
  fromReference: boolean;
}) {
  const typeKey = inferTypeKey(detail);
  const reference = resolveReference(detail, typeKey, isRtl);
  const status = localizeStatus(detail.status_normalized, isRtl);
  const typeText = localizeTypeValue(typeKey, isRtl);

  return (
    <div dir={isRtl ? "rtl" : "ltr"} className="space-y-4 p-4">
      <section className="rounded-lg border border-[#E8C99A] bg-white p-4 shadow-sm">
        <p className="mb-1 text-center text-[10px] uppercase tracking-widest text-stone-400">
          {isRtl ? "المملكة الأردنية الهاشمية – ديوان التشريع والرأي" : "Hashemite Kingdom of Jordan – Legislation Bureau"}
        </p>
        <h2 className="text-center font-arabic text-base font-bold text-stone-800">{detail.title_ar || detail.title_en}</h2>
        <div className="mt-3 grid grid-cols-1 gap-2 text-xs text-stone-700 sm:grid-cols-2">
          <MetaRow label={isRtl ? "النوع" : "Type"} value={typeText} />
          <MetaRow label={isRtl ? "الحالة" : "Status"} value={status} />
          <MetaRow label={isRtl ? "تاريخ النشر" : "Publication Date"} value={formatDate(detail.publication_date, isRtl)} />
          <MetaRow label={isRtl ? "تاريخ النفاذ" : "Effective Date"} value={formatDate(detail.effective_date, isRtl)} />
          <MetaRow label={reference.label} value={reference.value} />
          <MetaRow label={isRtl ? "المعرّف" : "Identifier"} value={cleanText(detail.doc_slug)} mono />
        </div>
        <div className="mt-3">
          <Link
            href={`/assistant?law=${encodeURIComponent(detail.doc_slug)}`}
            className="inline-flex rounded-full border border-stone-300 bg-stone-50 px-3 py-1 text-xs font-semibold text-stone-700 hover:bg-stone-100"
          >
            {isRtl ? "اسأل عن هذا التشريع" : "Ask about this law"}
          </Link>
        </div>
      </section>

      <section className="rounded-lg border border-[#E8C99A] bg-white p-4 shadow-sm">
        <p className="mb-2 text-xs font-semibold text-stone-600">
          {fromReference
            ? isRtl
              ? `المقاطع القانونية المسترجعة (${sections.length})`
              : `Retrieved legal sections (${sections.length})`
            : isRtl
              ? `النص القانوني (${sections.length})`
              : `Legal Text (${sections.length})`}
        </p>
        <div className="space-y-3">
          {sections.map((section) => (
            <article key={section.section_id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              {cleanText(section.section_label) && cleanText(section.section_label).toLowerCase() !== "summary" ? (
                <p className="mb-1 text-xs font-bold text-stone-600">{section.section_label}</p>
              ) : null}
              <p className={cn("text-sm leading-relaxed text-slate-700", isRtl && "font-arabic text-right")} style={{ whiteSpace: "pre-wrap" }}>
                {section.raw_text || section.normalized_text}
              </p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

function MetaRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <p className={cn("rounded-md border border-stone-200 bg-stone-50 px-2.5 py-2", mono && "font-mono")}>
      <span className="font-semibold text-stone-700">{label}: </span>
      <span className="text-stone-800">{value || "—"}</span>
    </p>
  );
}
