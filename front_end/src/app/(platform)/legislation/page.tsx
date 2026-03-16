"use client";

/**
 * Legislation Explorer page.
 */

import { useEffect, useState } from "react";
import { Search, Upload, Scale } from "lucide-react";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import DataTable      from "@/components/ui/DataTable";
import type { Column }  from "@/components/ui/DataTable";
import { useRouter }     from "next/navigation";
import { useAuth }       from "@/contexts/AuthContext";
import { usePermission } from "@/hooks/usePermission";
import { api } from "@/lib/api";
import type { Regulation } from "@/types/api";
import LegislationViewer, { type LegislationInfo } from "@/components/ui/LegislationViewer";

const COLUMNS: Column<Record<string, unknown>>[] = [
  {
    key: "titleAr", header: "Title (Arabic)",
    render: (v) => <span className="font-arabic font-medium text-slate-800">{String(v)}</span>,
  },
  { key: "titleEn",  header: "Title (English)", sortable: true },
  { key: "category", header: "Category",        sortable: true,
    render: (v) => (
      <span className="badge badge-draft">{String(v)}</span>
    ),
  },
  { key: "status", header: "Status", sortable: true,
    render: (v) => {
      const map: Record<string, string> = {
        active: "badge-active", superseded: "badge-minor",
        draft: "badge-draft", repealed: "badge-critical",
      };
      return <span className={`badge ${map[String(v)] ?? ""}`}>{String(v)}</span>;
    },
  },
  { key: "conflictCount", header: "Conflicts", sortable: true,
    render: (v) => (
      <span className={`badge ${Number(v) > 0 ? "badge-critical" : "badge-active"}`}>
        {String(v)}
      </span>
    ),
  },
  { key: "publishedAt", header: "Published", sortable: true },
];

export default function LegislationPage() {
  const { user } = useAuth();
  const isRtl     = user?.preferredLang === "ar";
  const canUpload   = usePermission("regulation.upload");
  const router       = useRouter();

  const [regulations, setRegulations] = useState<Regulation[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [query, setQuery] = useState("");
  const [selectedLegislation, setSelectedLegislation] = useState<LegislationInfo | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const response = await api.regulations.list();
        const payload = response.data as { items?: Regulation[]; total?: number };
        const items = Array.isArray(payload.items) ? payload.items : [];
        setRegulations(items);
        setTotalCount(typeof payload.total === "number" ? payload.total : items.length);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const filtered = regulations.filter((r) => {
    const q = query.toLowerCase();
    return !q || r.titleEn.toLowerCase().includes(q) || r.titleAr.includes(q);
  }) as unknown as Record<string, unknown>[];

  const openLegislation = (row: Record<string, unknown>) => {
    const info: LegislationInfo = {
      articleNumber: "1",
      lawName: String(row.titleAr ?? row.titleEn ?? "Unknown legislation"),
      url: typeof row.sourceUrl === "string" && row.sourceUrl ? row.sourceUrl : undefined,
      docSlug:
        (typeof row.docSlug === "string" && row.docSlug) ||
        (typeof row.id === "string" && row.id)
          ? String((row.docSlug as string | undefined) ?? (row.id as string))
          : undefined,
    };
    setSelectedLegislation(info);
  };

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div className="page-heading">
          <div>
            <h1 className="page-title">
              {isRtl ? "مستعرض التشريعات" : "Legislation Explorer"}
            </h1>
            <p className="page-subtitle">
              {isRtl ? "تصفح كافة اللوائح والقوانين الأردنية" : "Browse all Jordanian laws and regulations"}
            </p>
          </div>
          {canUpload && (
            <button
              className="btn-primary"
              onClick={() => router.push("/legislation/upload")}
            >
              <Upload className="h-4 w-4" />
              {isRtl ? "رفع تشريع" : "Upload Legislation"}
            </button>
          )}
        </div>

        {/* ── Hero slogan ─────────────────────────────────────────────── */}
        <div className="rounded-2xl border border-petra-200 bg-gradient-to-l from-[#8B0000] to-[#4A0000] px-6 py-5 shadow-shemagh">
          <div className="flex items-center gap-3">
            <svg viewBox="0 0 24 24" className="h-8 w-8 shrink-0 text-[#D2B48C]" fill="currentColor" aria-hidden="true">
              <polygon points="12,2 13.74,8.4 19.82,5.77 15.9,11.11 21.75,14.22 15.13,14.49 16.34,21.01 12,16 7.66,21.01 8.87,14.49 2.25,14.22 8.1,11.11 4.18,5.77 10.26,8.4" />
            </svg>
            <div>
              <p className="font-arabic text-lg font-bold text-white leading-snug">
                الانس: رفيقك الذكي في استكشاف التشريعات الأردنية
              </p>
              <p className="mt-0.5 text-xs text-red-200/70">
                Al-Unss: Your Smart Companion in Exploring Jordanian Legislation
              </p>
            </div>
          </div>
        </div>

        {/* ── Total Legislations stat card ──────────────────────────── */}
        <div className="flex items-center gap-5 rounded-xl border border-petra-200 bg-petra-50 px-6 py-5 shadow-sm">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-brand-700 shadow">
            <Scale className="h-7 w-7 text-white" aria-hidden="true" />
          </div>
          <div>
            <p className="text-3xl font-extrabold tabular-nums text-brand-900">
              {totalCount.toLocaleString("en-US")}
            </p>
            <p className="mt-0.5 text-sm font-medium text-brand-700">
              {isRtl ? "إجمالي التشريعات المسجّلة" : "Total Registered Legislations"}
            </p>
          </div>
        </div>

        {/* Search bar */}
        <div className="relative max-w-md">
          <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={isRtl ? "ابحث في التشريعات…" : "Search legislation…"}
            className="w-full rounded-lg border border-border bg-surface py-2.5 ps-9 pe-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
          />
        </div>

        {loading ? (
          <p className="text-sm text-slate-500">{isRtl ? "جارٍ تحميل التشريعات..." : "Loading legislations..."}</p>
        ) : (
          <DataTable columns={COLUMNS} data={filtered} rowKey="id" pageSize={8} onRowClick={openLegislation} />
        )}

        {selectedLegislation && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
            <div className="h-[85vmin] w-[85vmin] max-h-[40rem] max-w-[40rem] min-h-[20rem] min-w-[20rem] overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl">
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
