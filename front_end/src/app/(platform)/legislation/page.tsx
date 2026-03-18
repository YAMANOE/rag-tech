"use client";

import { useEffect, useMemo, useState } from "react";
import { Search, Upload, Scale } from "lucide-react";
import { useRouter } from "next/navigation";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import DataTable from "@/components/ui/DataTable";
import type { Column } from "@/components/ui/DataTable";
import LegislationViewer, { type LegislationInfo } from "@/components/ui/LegislationViewer";
import { useAuth } from "@/contexts/AuthContext";
import { usePermission } from "@/hooks/usePermission";
import { api } from "@/lib/api";
import type { Regulation } from "@/types/api";

type LegislationTypeKey = "law" | "regulation" | "instructions" | "agreement" | "other";

function cleanText(value: unknown): string {
  return String(value ?? "").trim();
}

function normalizeDocNumber(value: unknown): string {
  const token = cleanText(value);
  if (!token) return "";
  if (token === "0" || token === "00" || token === "000") return "";
  if (token.toLowerCase() === "unknown" || token.toLowerCase() === "null") return "";
  return token;
}

function normalizeIssueYear(value: unknown): string {
  const token = cleanText(value);
  if (!token) return "";
  if (token === "0" || token === "0000") return "";
  if (token.toLowerCase() === "unknown" || token.toLowerCase() === "null") return "";
  return token;
}

function sanitizeArabicTitle(rawTitle: unknown, row: Regulation): string {
  const title = cleanText(rawTitle);
  if (!title) return "";
  const docNumber = normalizeDocNumber(row.docNumber);
  if (/رقم\s*0+\s*لسنة\s*\d{4}/.test(title)) {
    if (docNumber) {
      return title.replace(/رقم\s*0+\s*لسنة/g, `رقم ${docNumber} لسنة`);
    }
    return title.replace(/\s*رقم\s*0+\s*لسنة\s*\d{4}/g, "");
  }
  return title;
}

function extractFromSlug(docSlug: string): { number: string; year: string } {
  const slug = cleanText(docSlug).toLowerCase();
  const match = slug.match(/^(law|regulation|instructions?|instruction|agreement)-(\d{4})-(\d{1,4})$/);
  if (!match) return { number: "", year: "" };
  const year = match[2];
  const number = match[3] === "0" ? "" : match[3];
  return { number, year };
}

function extractFromTitle(titleAr: string): { number: string; year: string } {
  const title = cleanText(titleAr);
  const match = title.match(/رقم\s*([0-9]{1,4})\s*لسنة\s*([0-9]{4})/);
  if (!match) return { number: "", year: "" };
  const number = match[1] === "0" ? "" : match[1];
  return { number, year: match[2] };
}

function resolveReferenceFields(row: Regulation): {
  typeKey: LegislationTypeKey;
  number: string;
  year: string;
  applicable: boolean;
  officialReference: string;
} {
  const typeKey = resolveTypeKey(row);
  let number = normalizeDocNumber(row.docNumber);
  let year = normalizeIssueYear(row.issueYear);

  if (number && year && /^\d{4}$/.test(number) && /^\d{1,3}$/.test(year)) {
    const temp = number;
    number = year;
    year = temp;
  }

  const fromSlug = extractFromSlug(cleanText(row.docSlug || row.id));
  if (!number && fromSlug.number) number = fromSlug.number;
  if (!year && fromSlug.year) year = fromSlug.year;

  const fromTitle = extractFromTitle(cleanText(row.titleAr));
  if (!number && fromTitle.number) number = fromTitle.number;
  if (!year && fromTitle.year) year = fromTitle.year;

  const applicable = row.numberApplicable ?? (typeKey === "law" || typeKey === "regulation" || typeKey === "instructions");
  const officialReference = cleanText(row.officialReference);
  return { typeKey, number, year, applicable, officialReference };
}

function getLegislationNumberLabel(row: Regulation, isRtl: boolean): string {
  const resolved = resolveReferenceFields(row);
  if (!resolved.applicable) {
    if (resolved.officialReference) return isRtl ? `مرجع ${resolved.officialReference}` : `Ref ${resolved.officialReference}`;
    if (resolved.number && resolved.year) return isRtl ? `مرجع ${resolved.number}/${resolved.year}` : `Ref ${resolved.number}/${resolved.year}`;
    if (resolved.number) return isRtl ? `مرجع ${resolved.number}` : `Ref ${resolved.number}`;
    return isRtl ? "غير منطبق" : "N/A";
  }
  if (resolved.number && resolved.year) return isRtl ? `رقم ${resolved.number} لسنة ${resolved.year}` : `${resolved.number}/${resolved.year}`;
  if (resolved.number) return isRtl ? `رقم ${resolved.number}` : resolved.number;
  return isRtl ? "غير متوفر" : "Unavailable";
}

function resolveTypeKey(row: Regulation): LegislationTypeKey {
  const explicit = cleanText(row.docTypeKey).toLowerCase();
  if (explicit === "law" || explicit === "regulation" || explicit === "instructions" || explicit === "agreement") {
    return explicit;
  }
  const lookup = `${cleanText(row.docTypeLabel)} ${cleanText(row.category)} ${cleanText(row.titleAr)} ${cleanText(row.docSlug)}`.toLowerCase();
  if (lookup.includes("law") || lookup.includes("قانون") || lookup.startsWith("law-")) return "law";
  if (lookup.includes("regulation") || lookup.includes("نظام") || lookup.startsWith("regulation-")) return "regulation";
  if (lookup.includes("instruction") || lookup.includes("تعليم") || lookup.startsWith("instructions-")) return "instructions";
  if (lookup.includes("agreement") || lookup.includes("اتفاق") || lookup.startsWith("agreement-")) return "agreement";
  return "other";
}

function getTypeLabel(type: LegislationTypeKey, isRtl: boolean): string {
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
  if (!isRtl) return key || "unknown";
  const map: Record<string, string> = {
    active: "ساري",
    superseded: "معدل/مستبدل",
    draft: "مسودة",
    repealed: "ملغى",
  };
  return map[key] ?? "غير معروف";
}

function localizeCategory(value: unknown, isRtl: boolean): string {
  const raw = cleanText(value);
  if (!raw) return isRtl ? "غير متوفر" : "Unavailable";
  if (!isRtl) return raw;
  const map: Record<string, string> = {
    agreement: "اتفاقية",
    law: "قانون",
    regulation: "نظام",
    instructions: "تعليمات",
    unknown: "غير معروف",
    general: "عام",
  };
  return map[raw.toLowerCase()] ?? raw;
}

function formatPublishedDate(rawDate: unknown, locale: string, isRtl: boolean): string {
  const value = cleanText(rawDate);
  if (!value) return isRtl ? "غير متوفر" : "Unavailable";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(locale);
}

export default function LegislationPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const locale = isRtl ? "ar-JO" : "en-US";
  const canUpload = usePermission("regulation.upload");
  const router = useRouter();

  const [regulations, setRegulations] = useState<Regulation[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [listError, setListError] = useState("");
  const [query, setQuery] = useState("");
  const [selectedLegislation, setSelectedLegislation] = useState<LegislationInfo | null>(null);
  const [sectionQuery, setSectionQuery] = useState("");
  const [sectionResults, setSectionResults] = useState<Record<string, unknown>[]>([]);
  const [sectionLoading, setSectionLoading] = useState(false);
  const [sectionSearched, setSectionSearched] = useState(false);
  const [sectionError, setSectionError] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | LegislationTypeKey>("all");

  useEffect(() => {
    void (async () => {
      setLoading(true);
      setListError("");
      try {
        const response = await api.regulations.list();
        const payload = response.data as { items?: Regulation[]; total?: number };
        const items = Array.isArray(payload.items) ? payload.items : [];
        setRegulations(items);
        setTotalCount(typeof payload.total === "number" ? payload.total : items.length);
      } catch {
        setListError(isRtl ? "فشل تحميل قائمة التشريعات." : "Failed to load legislation list.");
      } finally {
        setLoading(false);
      }
    })();
  }, [isRtl]);

  const typeCounts = useMemo(() => {
    const counts: Record<LegislationTypeKey, number> = {
      law: 0,
      regulation: 0,
      instructions: 0,
      agreement: 0,
      other: 0,
    };
    for (const row of regulations) {
      counts[resolveTypeKey(row)] += 1;
    }
    return counts;
  }, [regulations]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return regulations.filter((row) => {
      const typeKey = resolveTypeKey(row);
      if (typeFilter !== "all" && typeKey !== typeFilter) return false;
      if (!q) return true;
      const titleAr = sanitizeArabicTitle(row.titleAr, row).toLowerCase();
      const docSlug = cleanText(row.docSlug || row.id).toLowerCase();
      const numberLabel = getLegislationNumberLabel(row, false).toLowerCase().replace("ref ", "");
      return (
        titleAr.includes(q) ||
        docSlug.includes(q) ||
        numberLabel.includes(q)
      );
    });
  }, [query, regulations, typeFilter]);

  const columns = useMemo<Column<Regulation>[]>(() => {
    const statusStyle: Record<string, string> = {
      active: "border border-emerald-200 bg-emerald-50 text-emerald-700",
      superseded: "border border-amber-200 bg-amber-50 text-amber-700",
      draft: "border border-slate-200 bg-slate-50 text-slate-700",
      repealed: "border border-rose-200 bg-rose-50 text-rose-700",
    };
    const typeStyle: Record<LegislationTypeKey, string> = {
      law: "border border-sky-200 bg-sky-50 text-sky-700",
      regulation: "border border-indigo-200 bg-indigo-50 text-indigo-700",
      instructions: "border border-violet-200 bg-violet-50 text-violet-700",
      agreement: "border border-cyan-200 bg-cyan-50 text-cyan-700",
      other: "border border-slate-200 bg-slate-50 text-slate-700",
    };
    return [
      {
        key: "titleAr",
        header: isRtl ? "العنوان العربي" : "Title (Arabic)",
        sortable: true,
        render: (value, row) => {
          const title = sanitizeArabicTitle(value, row);
          return (
            <span title={title} className="line-clamp-1 font-arabic font-medium text-slate-800">
              {title || (isRtl ? "غير متوفر" : "Unavailable")}
            </span>
          );
        },
      },
      {
        key: "docNumber",
        header: isRtl ? "رقم التشريع" : "Legislation Number",
        sortable: true,
        render: (_value, row) => getLegislationNumberLabel(row, isRtl),
      },
      {
        key: "docTypeKey",
        header: isRtl ? "النوع" : "Type",
        sortable: true,
        render: (_value, row) => {
          const typeKey = resolveTypeKey(row);
          return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${typeStyle[typeKey]}`}>{getTypeLabel(typeKey, isRtl)}</span>;
        },
      },
      {
        key: "status",
        header: isRtl ? "الحالة" : "Status",
        sortable: true,
        render: (value) => {
          const key = cleanText(value).toLowerCase();
          return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusStyle[key] ?? statusStyle.draft}`}>{localizeStatus(value, isRtl)}</span>;
        },
      },
      {
        key: "category",
        header: isRtl ? "الفئة" : "Category",
        sortable: true,
        render: (value) => (
          <span className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
            {localizeCategory(value, isRtl)}
          </span>
        ),
      },
      {
        key: "publishedAt",
        header: isRtl ? "تاريخ النشر" : "Published",
        sortable: true,
        render: (value) => formatPublishedDate(value, locale, isRtl),
      },
    ];
  }, [isRtl, locale]);

  const openLegislation = (row: Regulation) => {
    setSelectedLegislation({
      articleNumber: "1",
      lawName: sanitizeArabicTitle(row.titleAr, row) || cleanText(row.docSlug || row.id) || (isRtl ? "تشريع" : "Legislation"),
      url: typeof row.sourceUrl === "string" && row.sourceUrl ? row.sourceUrl : undefined,
      docSlug:
        (typeof row.docSlug === "string" && row.docSlug) ||
        (typeof row.id === "string" && row.id)
          ? String(row.docSlug ?? row.id)
          : undefined,
    });
  };

  const handleSectionSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sectionQuery.trim()) return;
    setSectionLoading(true);
    setSectionError("");
    setSectionResults([]);
    setSectionSearched(true);
    try {
      const res = await api.legislation.searchSections(sectionQuery.trim(), 20);
      const rows = Array.isArray(res.data) ? (res.data as Record<string, unknown>[]) : [];
      setSectionResults(rows);
    } catch {
      setSectionError(isRtl ? "فشل البحث داخل المواد" : "Failed to search within articles");
    } finally {
      setSectionLoading(false);
    }
  };

  const typeTabs: Array<{ key: "all" | LegislationTypeKey; labelAr: string; labelEn: string; count?: number }> = [
    { key: "all", labelAr: "الكل", labelEn: "All", count: regulations.length },
    { key: "law", labelAr: "قوانين", labelEn: "Laws", count: typeCounts.law },
    { key: "regulation", labelAr: "أنظمة", labelEn: "Regulations", count: typeCounts.regulation },
    { key: "instructions", labelAr: "تعليمات", labelEn: "Instructions", count: typeCounts.instructions },
    { key: "agreement", labelAr: "اتفاقيات", labelEn: "Agreements", count: typeCounts.agreement },
    { key: "other", labelAr: "أخرى", labelEn: "Other", count: typeCounts.other },
  ];

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-4">
        <div className="page-heading">
          <div>
            <h1 className="page-title">{isRtl ? "مستعرض التشريعات" : "Legislation Explorer"}</h1>
            <p className="page-subtitle">
              {isRtl ? "تصفح القوانين والأنظمة والتعليمات والاتفاقيات من قاعدة البيانات الفعلية." : "Browse laws, regulations, instructions, and agreements from real records."}
            </p>
          </div>
          {canUpload && (
            <button className="btn-primary" onClick={() => router.push("/legislation/upload")}>
              <Upload className="h-4 w-4" />
              {isRtl ? "رفع تشريع" : "Upload Legislation"}
            </button>
          )}
        </div>

        <div className="rounded-lg border border-border bg-surface p-3 shadow-card">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-700">
                <Scale className="h-4 w-4 text-white" aria-hidden="true" />
              </div>
              <div>
                <p className="text-xs text-slate-500">{isRtl ? "إجمالي التشريعات" : "Total Legislations"}</p>
                <p className="text-lg font-bold text-slate-900">{totalCount.toLocaleString(locale)}</p>
              </div>
            </div>
            <div className="ms-auto flex flex-wrap gap-2">
              <CompactCount label={isRtl ? "قوانين" : "Laws"} count={typeCounts.law} />
              <CompactCount label={isRtl ? "أنظمة" : "Regulations"} count={typeCounts.regulation} />
              <CompactCount label={isRtl ? "تعليمات" : "Instructions"} count={typeCounts.instructions} />
              <CompactCount label={isRtl ? "اتفاقيات" : "Agreements"} count={typeCounts.agreement} />
            </div>
          </div>
          <div className="mt-2">
            <button onClick={() => router.push("/drafting")} className="inline-flex items-center gap-2 rounded-full border border-border bg-surface-subtle px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50">
              <span>{isRtl ? "دعم الصياغة" : "Drafting Support"}</span>
              <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[11px]">{totalCount > 0 ? totalCount.toLocaleString(locale) : isRtl ? "غير متوفر" : "Unavailable"}</span>
            </button>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface p-3 shadow-card">
          <div className="relative max-w-xl">
            <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={isRtl ? "ابحث باسم التشريع أو رقمه أو المعرّف" : "Search by title, number, or identifier"}
              className="w-full rounded-lg border border-border bg-surface py-2.5 ps-9 pe-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
            />
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {typeTabs.map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setTypeFilter(tab.key)}
                className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-semibold transition ${
                  typeFilter === tab.key
                    ? "border-brand-700 bg-brand-700 text-white shadow-sm"
                    : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                <span>{isRtl ? tab.labelAr : tab.labelEn}</span>
                <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${typeFilter === tab.key ? "bg-white/20 text-white" : "bg-slate-200 text-slate-700"}`}>
                  {tab.count ?? 0}
                </span>
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSectionSearch} className="space-y-3 rounded-lg border border-border bg-surface p-3 shadow-card">
          <p className="text-sm font-semibold text-slate-800">
            {isRtl ? "البحث داخل مواد التشريع" : "Search inside legislation articles"}
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="search"
              value={sectionQuery}
              onChange={(e) => setSectionQuery(e.target.value)}
              placeholder={isRtl ? "اكتب عبارة قانونية للبحث داخل المواد..." : "Type a legal phrase to search inside article text..."}
              className="w-full rounded-lg border border-border bg-surface-subtle px-3 py-2 text-sm text-slate-900"
            />
            <button
              type="submit"
              disabled={sectionLoading || !sectionQuery.trim()}
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
            >
              {sectionLoading ? (isRtl ? "جارٍ البحث..." : "Searching...") : isRtl ? "البحث داخل المواد" : "Search Articles"}
            </button>
          </div>
          {sectionError ? <p className="text-xs text-red-700">{sectionError}</p> : null}
          {sectionResults.length > 0 ? (
            <div className="space-y-2">
              {sectionResults.slice(0, 6).map((row, idx) => (
                <button
                  key={`${String(row.doc_slug)}-${String(row.section_id)}-${idx}`}
                  type="button"
                  onClick={() =>
                    setSelectedLegislation({
                      articleNumber: String(row.section_label || row.section_id || "1"),
                      lawName: String(row.title_ar || row.title_en || row.doc_slug || "Law"),
                      docSlug: String(row.doc_slug || ""),
                      focusSectionLabel: String(row.section_label || ""),
                      excerpt: String(row.snippet || ""),
                      fromReference: true,
                    })
                  }
                  className="w-full rounded-lg border border-border bg-surface-subtle px-3 py-2 text-start hover:bg-slate-50"
                >
                  <p className="text-sm font-semibold text-slate-800">{String(row.title_ar || row.title_en || row.doc_slug)}</p>
                  <p className="text-xs text-slate-600">{String(row.section_label || row.section_id || "—")}</p>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-500">{String(row.snippet || "")}</p>
                </button>
              ))}
            </div>
          ) : null}
          {sectionSearched && !sectionLoading && sectionResults.length === 0 && !sectionError ? (
            <div className="rounded-lg border border-dashed border-border bg-surface-subtle px-3 py-4 text-center text-xs text-slate-600">
              {isRtl ? "لا توجد نتائج مواد موثقة لهذا الاستعلام." : "No verified article-level results were found for this query."}
            </div>
          ) : null}
        </form>

        {listError ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{listError}</div>
        ) : loading ? (
          <p className="text-sm text-slate-500">{isRtl ? "جارٍ تحميل التشريعات..." : "Loading legislations..."}</p>
        ) : filtered.length > 0 ? (
          <DataTable columns={columns} data={filtered} rowKey="id" pageSize={8} onRowClick={openLegislation} />
        ) : (
          <div className="rounded-xl border border-dashed border-border bg-surface-subtle px-4 py-6 text-center">
            <p className="text-sm font-semibold text-slate-700">{isRtl ? "لا توجد نتائج" : "No Results"}</p>
            <p className="mt-1 text-xs text-slate-500">
              {isRtl ? "جرّب البحث باسم القانون أو المعرف الرسمي أو تصفية نوع التشريع." : "Try searching by title/identifier or changing the type filter."}
            </p>
          </div>
        )}

        {selectedLegislation && (
          <div className="fixed inset-0 z-50 flex items-stretch justify-end bg-black/45 sm:p-4">
            <div className="h-full w-full max-w-2xl overflow-hidden rounded-none border border-border bg-surface shadow-2xl sm:rounded-2xl">
              <LegislationViewer
                legislation={selectedLegislation}
                onClose={() => setSelectedLegislation(null)}
                isRtl={isRtl}
              />
            </div>
          </div>
        )}
      </div>
    </ProtectedRoute>
  );
}

function CompactCount({ label, count }: { label: string; count: number }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700">
      <span>{label}</span>
      <span className="rounded-full bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold">{count}</span>
    </span>
  );
}
