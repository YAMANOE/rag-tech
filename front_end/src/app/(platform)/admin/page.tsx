"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  Clock3,
  Database,
  FileWarning,
  Shield,
  Users,
} from "lucide-react";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { usePermission } from "@/hooks/usePermission";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { DashboardAnalytics } from "@/types/api";

type RecentAuditItem = {
  id: string;
  userId: string;
  actionCode: string;
  resourceType: string;
  outcome: string;
  createdAt: string;
};

export default function AdminDashboardPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const canManageUsers = usePermission("user.write");

  const [analytics, setAnalytics] = useState<DashboardAnalytics | null>(null);
  const [recentAudits, setRecentAudits] = useState<RecentAuditItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const run = async () => {
      try {
        const [statsResponse, auditsResponse] = await Promise.all([
          api.dashboard.stats(),
          api.dashboard.recentAudits(6),
        ]);
        setAnalytics(statsResponse.data as DashboardAnalytics);
        setRecentAudits((auditsResponse.data.audits ?? []) as RecentAuditItem[]);
      } finally {
        setLoading(false);
      }
    };

    void run();
  }, []);

  const cards = useMemo(() => {
    if (!analytics) return [];
    return [
      {
        labelAr: "إجمالي التشريعات",
        labelEn: "Regulations",
        value: analytics.overview.totalRegulations,
        icon: Database,
      },
      {
        labelAr: "المستخدمون النشطون",
        labelEn: "Active Users",
        value: analytics.overview.activeUsers,
        icon: Users,
      },
      {
        labelAr: "التعارضات المفتوحة",
        labelEn: "Open Conflicts",
        value: analytics.overview.openConflicts,
        icon: FileWarning,
      },
      {
        labelAr: "متوسط زمن الإجابة",
        labelEn: "Avg Assistant Latency",
        value: `${Math.round(analytics.overview.averageAssistantLatencyMs)} ms`,
        icon: Clock3,
      },
      {
        labelAr: "تغطية الفهرسة",
        labelEn: "Embedding Coverage",
        value: `${Math.round(analytics.indexing.coveragePercent)}%`,
        icon: Activity,
      },
    ];
  }, [analytics]);

  return (
    <ProtectedRoute requiredPermissions={["user.read"]}>
      <div className="space-y-6">
        <div className="page-heading">
          <div>
            <h1 className="page-title">
              {isRtl ? "لوحة التحليل والإدارة" : "Operations & Analytics"}
            </h1>
            <p className="page-subtitle">
              {isRtl
                ? "مؤشرات حقيقية من PostgreSQL وNebulaGraph لحالة المنصة"
                : "Live operational metrics from PostgreSQL and NebulaGraph"}
            </p>
          </div>
          <div className="flex gap-2">
            <Link
              href="/admin/audit-logs"
              className="rounded-lg border border-border bg-surface px-4 py-2 text-sm font-medium text-slate-700 transition hover:border-brand-300 hover:text-brand-700"
            >
              {isRtl ? "سجلات التدقيق" : "Audit Logs"}
            </Link>
            {canManageUsers ? (
              <Link
                href="/admin/manage-users"
                className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-800"
              >
                {isRtl ? "إدارة المستخدمين" : "Manage Users"}
              </Link>
            ) : null}
          </div>
        </div>

        {loading || !analytics ? (
          <div className="rounded-xl border border-border bg-surface p-10 text-center text-slate-500">
            {isRtl ? "جارٍ تحميل التحليلات..." : "Loading analytics..."}
          </div>
        ) : (
          <>
            <section className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
              {cards.map((card) => {
                const Icon = card.icon;
                return (
                  <div
                    key={card.labelEn}
                    className="rounded-2xl border border-border bg-surface px-5 py-4 shadow-card"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-widest text-slate-400">
                          {isRtl ? card.labelAr : card.labelEn}
                        </p>
                        <p className="mt-2 text-3xl font-bold text-slate-900">{card.value}</p>
                      </div>
                      <div className="rounded-full bg-brand-50 p-3 text-brand-700">
                        <Icon className="h-5 w-5" />
                      </div>
                    </div>
                  </div>
                );
              })}
            </section>

            <section className="grid grid-cols-1 gap-6 xl:grid-cols-3">
              <Panel titleAr="توزيع الأدوار" titleEn="Role Breakdown">
                <MetricBars
                  rows={analytics.roleBreakdown.map((row) => ({
                    label: row.role,
                    value: row.total,
                    tone: "brand",
                  }))}
                />
              </Panel>

              <Panel titleAr="حدة التعارضات" titleEn="Conflict Severity">
                <MetricBars
                  rows={analytics.conflictsBySeverity.map((row) => ({
                    label: row.severity,
                    value: row.total,
                    tone:
                      row.severity === "critical"
                        ? "danger"
                        : row.severity === "major"
                          ? "warning"
                          : "brand",
                  }))}
                />
              </Panel>

              <Panel titleAr="نشاط الاستعلامات" titleEn="Assistant Query Volume">
                <MetricBars
                  rows={analytics.assistantQueriesByDay.map((row) => ({
                    label: row.day.slice(5),
                    value: row.total,
                    tone: "brand",
                  }))}
                />
              </Panel>
            </section>

            <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              <Panel titleAr="حالة الفهرسة والاسترجاع" titleEn="Indexing Coverage">
                <div className="space-y-3">
                  <div className="rounded-xl border border-border bg-surface-subtle px-4 py-3">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-semibold text-slate-800">
                        {isRtl ? "التغطية الحالية" : "Current Coverage"}
                      </p>
                      <p className="text-lg font-bold text-slate-900">
                        {analytics.indexing.coveragePercent.toFixed(1)}%
                      </p>
                    </div>
                    <p className="mt-2 text-xs text-slate-500">
                      {isRtl
                        ? `${analytics.indexing.embeddedPassages} من أصل ${analytics.indexing.totalPassages} مقطع مفهرس`
                        : `${analytics.indexing.embeddedPassages} of ${analytics.indexing.totalPassages} passages embedded`}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <MiniStat
                      label={isRtl ? "قيد الانتظار" : "Pending"}
                      value={analytics.indexing.pendingJobs}
                    />
                    <MiniStat
                      label={isRtl ? "فاشلة" : "Failed"}
                      value={analytics.indexing.failedJobs}
                    />
                  </div>
                  {analytics.indexing.latestIngestionRun ? (
                    <div className="rounded-xl border border-border bg-surface-subtle px-4 py-3">
                      <p className="text-sm font-semibold text-slate-800">
                        {isRtl ? "آخر تشغيل ingest" : "Latest Ingestion Run"}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {analytics.indexing.latestIngestionRun.dataset}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        {isRtl
                          ? `الملفات ${analytics.indexing.latestIngestionRun.filesProcessed} | المقاطع ${analytics.indexing.latestIngestionRun.passagesCreated}`
                          : `Files ${analytics.indexing.latestIngestionRun.filesProcessed} | Passages ${analytics.indexing.latestIngestionRun.passagesCreated}`}
                      </p>
                    </div>
                  ) : null}
                </div>
              </Panel>

              <Panel titleAr="أكثر التشريعات تعرضاً للتعارض" titleEn="Top Conflict Documents">
                <div className="space-y-3">
                  {analytics.topConflictDocuments.map((item) => (
                    <div
                      key={item.docSlug}
                      className="flex items-center justify-between rounded-xl border border-border bg-surface-subtle px-4 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-800">{item.titleAr}</p>
                        <p className="truncate text-xs text-slate-500">{item.docSlug}</p>
                      </div>
                      <div className="text-end">
                        <p className="text-lg font-bold text-slate-900">{item.conflictCount}/10</p>
                        <p className="text-[11px] text-slate-400">
                          {isRtl ? `العدد الفعلي ${item.rawConflictCount}` : `Raw ${item.rawConflictCount}`}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>

              <Panel titleAr="أحدث العمليات" titleEn="Recent Audit Activity">
                <div className="space-y-3">
                  {recentAudits.map((item) => (
                    <div
                      key={item.id}
                      className="rounded-xl border border-border bg-surface-subtle px-4 py-3"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-slate-800">{item.actionCode}</p>
                          <p className="truncate text-xs text-slate-500">{item.userId}</p>
                        </div>
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-1 text-[11px] font-semibold",
                            item.outcome === "success"
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-red-50 text-red-700",
                          )}
                        >
                          {item.outcome}
                        </span>
                      </div>
                      <p className="mt-2 text-[11px] text-slate-400">
                        {new Date(item.createdAt).toLocaleString()}
                      </p>
                    </div>
                  ))}
                </div>
              </Panel>
            </section>

            <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <InsightCard
                icon={<Shield className="h-4 w-4" />}
                title={isRtl ? "جلسات المساعد النشطة" : "Active Assistant Sessions"}
                value={analytics.overview.activeSessions}
                hint={isRtl ? "يعكس الطلبات المتفاعلة المحفوظة" : "Persisted conversation sessions"}
              />
              <InsightCard
                icon={<Activity className="h-4 w-4" />}
                title={isRtl ? "حجم التدقيق خلال 7 أيام" : "7-Day Audit Volume"}
                value={analytics.overview.recentAuditCount}
                hint={isRtl ? "آخر سبعة أيام" : "Last seven days"}
              />
              <InsightCard
                icon={<ArrowRight className="h-4 w-4" />}
                title={isRtl ? "آخر تاريخ مزامنة منشور" : "Latest Published Sync"}
                value={analytics.overview.lastSyncedAt || "—"}
                hint={isRtl ? "من بيانات التشريعات الحالية" : "Derived from current legislation metadata"}
              />
            </section>

            {/* ── Legal Intelligence V2 Tools ────────────────────── */}
            <section className="space-y-4">
              <h2 className="text-lg font-bold text-slate-900">
                {isRtl ? "أدوات الذكاء القانوني" : "Legal Intelligence Tools"}
              </h2>
              <p className="text-sm text-slate-500">
                {isRtl
                  ? "ميزات تحليلية متقدمة مدعومة بالذكاء الاصطناعي ومتصلة بالواجهة الخلفية V2."
                  : "Advanced analytical features powered by AI, connected to V2 backend APIs."}
              </p>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {[
                  {
                    title: isRtl ? "تحليل أثر التعديل" : "Amendment Impact Analysis",
                    desc: isRtl
                      ? "تحليل أثر تعديل قانون على التشريعات المرتبطة."
                      : "Analyze how amending one law cascades across related legislation.",
                    apiEndpoint: "/api/v2/amendment-impact/analyze",
                    pagePath: "/amendment-impact",
                    color: "bg-blue-50 text-blue-700",
                    id: "v2-amendment-impact",
                  },
                  {
                    title: isRtl ? "آلة الزمن" : "Time Machine",
                    desc: isRtl
                      ? "استعراض الجدول الزمني للقوانين ومقارنة الإصدارات."
                      : "Browse the timeline of law versions and compare diffs.",
                    apiEndpoint: "/api/v2/time-machine/laws/:slug",
                    pagePath: "/time-machine",
                    color: "bg-purple-50 text-purple-700",
                    id: "v2-time-machine",
                  },
                  {
                    title: isRtl ? "استخراج الالتزامات" : "Obligation Extraction",
                    desc: isRtl
                      ? "استخراج الالتزامات القانونية آلياً من النصوص التنظيمية."
                      : "Automatically extract legal obligations from regulatory text.",
                    apiEndpoint: "/api/v2/obligations/extract",
                    pagePath: "/obligations",
                    color: "bg-amber-50 text-amber-700",
                    id: "v2-obligations",
                  },
                  {
                    title: isRtl ? "مستكشف التعارضات V2" : "Conflict Explorer V2",
                    desc: isRtl
                      ? "تحليل تعارضات متقدم مع تصنيف ومبادئ حل."
                      : "Advanced conflict analysis with taxonomy and resolution principles.",
                    apiEndpoint: "/api/v2/conflicts/analyze",
                    pagePath: "/conflicts-v2",
                    color: "bg-red-50 text-red-700",
                    id: "v2-conflicts",
                  },
                  {
                    title: isRtl ? "مراجعة الصياغة" : "Drafting Review",
                    desc: isRtl
                      ? "مساعد لمراجعة مسودات التشريعات واكتشاف التداخلات."
                      : "AI assistant reviewing draft legislation for overlaps and ambiguities.",
                    apiEndpoint: "/api/v2/drafting/review",
                    pagePath: "/drafting",
                    color: "bg-emerald-50 text-emerald-700",
                    id: "v2-drafting",
                  },
                  {
                    title: isRtl ? "المحاكاة" : "What-If Simulation",
                    desc: isRtl
                      ? "محاكاة سيناريوهات افتراضية لتأثير تعديل مقترح."
                      : "Simulate hypothetical amendment scenarios and their impact.",
                    apiEndpoint: "/api/v2/simulations/what-if",
                    pagePath: "/simulations",
                    color: "bg-indigo-50 text-indigo-700",
                    id: "v2-simulation",
                  },
                ].map((tool) => (
                  <div
                    key={tool.id}
                    id={tool.id}
                    className="group rounded-2xl border border-border bg-surface p-5 shadow-card transition-shadow hover:shadow-lg"
                  >
                    <span className={cn("inline-block rounded-full px-3 py-1 text-[11px] font-bold uppercase tracking-wider", tool.color)}>
                      V2
                    </span>
                    <h3 className="mt-3 text-sm font-bold text-slate-800">{tool.title}</h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-500">{tool.desc}</p>
                    <p className="mt-3 rounded-lg bg-surface-subtle px-3 py-1.5 font-mono text-[11px] text-slate-400">
                      {tool.apiEndpoint}
                    </p>
                    <div className="mt-3 flex items-center justify-between gap-2">
                      <p className="rounded-lg border border-border bg-white px-2.5 py-1 font-mono text-[11px] text-brand-700">
                        {tool.pagePath}
                      </p>
                      <Link
                        href={tool.pagePath}
                        className="rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-800"
                      >
                        {isRtl ? "فتح الأداة" : "Open Tool"}
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </ProtectedRoute>
  );
}

function Panel({
  titleAr,
  titleEn,
  children,
}: {
  titleAr: string;
  titleEn: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-border bg-surface p-5 shadow-card">
      <h2 className="mb-4 text-base font-semibold text-slate-800">{titleAr} / {titleEn}</h2>
      {children}
    </section>
  );
}

function MetricBars({
  rows,
}: {
  rows: Array<{ label: string; value: number; tone: "brand" | "warning" | "danger" }>;
}) {
  const maxValue = Math.max(...rows.map((row) => row.value), 1);
  const tones = {
    brand: "bg-brand-700",
    warning: "bg-orange-500",
    danger: "bg-red-500",
  };

  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <div key={`${row.label}-${row.value}`}>
          <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
            <span>{row.label}</span>
            <span>{row.value}</span>
          </div>
          <div className="h-2 rounded-full bg-slate-100">
            <div
              className={cn("h-2 rounded-full", tones[row.tone])}
              style={{ width: `${Math.max(8, (row.value / maxValue) * 100)}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function InsightCard({
  icon,
  title,
  value,
  hint,
}: {
  icon: ReactNode;
  title: string;
  value: string | number;
  hint: string;
}) {
  return (
    <div className="rounded-2xl border border-border bg-surface px-5 py-4 shadow-card">
      <div className="mb-3 inline-flex rounded-full bg-surface-subtle p-2 text-brand-700">{icon}</div>
      <p className="text-sm font-semibold text-slate-800">{title}</p>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{hint}</p>
    </div>
  );
}

function MiniStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-border bg-surface-subtle px-4 py-3">
      <p className="text-[11px] uppercase tracking-widest text-slate-400">{label}</p>
      <p className="mt-2 text-xl font-bold text-slate-900">{value}</p>
    </div>
  );
}
