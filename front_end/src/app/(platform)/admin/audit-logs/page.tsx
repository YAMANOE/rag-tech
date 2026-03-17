"use client";

/**
 * Audit Logs page.
 * Displays the authz audit_logs table with historical data
 * AND a real-time console streaming app logs + new audits.
 */

import { useEffect, useState, useRef } from "react";
import { 
  Terminal, 
  Activity, 
  Zap, 
  Search, 
  ShieldAlert 
} from "lucide-react";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import DataTable      from "@/components/ui/DataTable";
import type { Column }  from "@/components/ui/DataTable";
import { useAuth }    from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import type { AuditLog, DashboardAnalytics } from "@/types/api";
import { cn } from "@/lib/utils";

const COLUMNS: Column<AuditLog>[] = [
  { key: "actorEmail",  header: "Actor Email", sortable: true,
    render: (v) => <span className="font-mono text-xs text-slate-700">{String(v)}</span>,
  },
  { key: "actionCode",  header: "Action Code", sortable: true,
    render: (v) => (
      <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
        {String(v)}
      </code>
    ),
  },
  { key: "resourceType", header: "Resource", sortable: true,
    render: (v) => <span className="badge badge-draft capitalize">{String(v)}</span>,
  },
  { key: "ipAddress", header: "IP Address",
    render: (v) => <span className="font-mono text-xs text-slate-500">{String(v)}</span>,
  },
  { key: "outcome", header: "Outcome", sortable: true,
    render: (v) => (
      <span className={`badge ${v === "success" ? "badge-active" : "badge-critical"}`}>
        {String(v)}
      </span>
    ),
  },
  { key: "createdAt", header: "Timestamp", sortable: true,
    render: (v) => new Date(String(v)).toLocaleString(),
  },
];

type LiveLog = {
  id: string;
  type: "app_log" | "audit";
  content: string;
  level?: string;
  timestamp: string;
};

export default function AuditLogsPage() {
  const { user } = useAuth();
  const isRtl    = user?.preferredLang === "ar";
  
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [analytics, setAnalytics] = useState<DashboardAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [query,  setQuery]  = useState("");
  const [filter, setFilter] = useState<"all" | "success" | "failure">("all");
  
  // Real-time stream state
  const [liveLogs, setLiveLogs] = useState<LiveLog[]>([]);
  const [isLive, setIsLive] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [liveLogs]);

  useEffect(() => {
    // 1. Initial load of historical logs
    void (async () => {
      try {
        const [response, statsResponse] = await Promise.all([
          api.auditLogs.list(),
          api.dashboard.stats(),
        ]);
        const payload = response.data as { logs?: AuditLog[] };
        setLogs(Array.isArray(payload.logs) ? payload.logs : []);
        setAnalytics(statsResponse.data as DashboardAnalytics);
      } finally {
        setLoading(false);
      }
    })();

    // 2. Setup SSE connection
    const eventSource = new EventSource("/api/v1/stream/logs");
    
    eventSource.onopen = () => setIsLive(true);
    eventSource.onerror = () => setIsLive(false);

    eventSource.addEventListener("log", (event) => {
      const data = JSON.parse(event.data);
      setLiveLogs((prev) => {
        const newLog: LiveLog = {
          id: Math.random().toString(36).substr(2, 9),
          type: "app_log",
          content: data.content,
          level: data.level,
          timestamp: new Date().toLocaleTimeString(),
        };
        // Append to end, keep last 100
        return [...prev, newLog].slice(-100);
      });
    });

    eventSource.addEventListener("audit", (event) => {
      const data = JSON.parse(event.data);
      
      setLiveLogs((prev) => {
        const newAudit: LiveLog = {
          id: `audit-${data.id}`,
          type: "audit",
          content: `[AUDIT] ${data.actor} performed ${data.action} -> ${data.outcome}`,
          timestamp: new Date(data.timestamp).toLocaleTimeString(),
        };
        // Append to end, keep last 100
        return [...prev, newAudit].slice(-100);
      });
      
      // Proactively refresh historical list to keep table in sync
      setLogs((prev) => {
        // Avoid duplicate additions if already in list
        if (prev.some(l => l.id === String(data.id))) return prev;
        
        const newAudit: AuditLog = {
          id: String(data.id),
          actorEmail: data.actor,
          actionCode: data.action,
          outcome: data.outcome,
          createdAt: data.timestamp,
          resourceType: "assistant",
          resourceId: String(data.id),
          ipAddress: "-",
          metadata: {},
        };
        return [newAudit, ...prev].slice(0, 500);
      });
    });

    return () => {
      eventSource.close();
    };
  }, []);

  const filtered = logs
    .filter((l) => filter === "all" || l.outcome === filter)
    .filter((l) => {
      const q = query.toLowerCase();
      return (
        !q ||
        l.actorEmail.toLowerCase().includes(q) ||
        l.actionCode.toLowerCase().includes(q)
      );
    });

  const failureCount = logs.filter((l) => l.outcome === "failure").length;

  return (
    <ProtectedRoute requiredPermissions={["audit.read"]}>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="page-heading">
            <div>
              <h1 className="page-title text-2xl font-bold">
                {isRtl ? "سجلات التدقيق والمراقبة" : "Audit & System Monitoring"}
              </h1>
              <p className="page-subtitle text-slate-500">
                {isRtl
                  ? "سجل كامل بجميع الإجراءات وبث مباشر لحالة النظام"
                  : "Immutable record of all user actions and real-time system logs"}
              </p>
            </div>
          </div>

          <div className={cn(
            "flex items-center gap-2 rounded-full px-4 py-1.5 text-[10px] font-bold uppercase tracking-wider transition-all",
            isLive 
              ? "bg-emerald-50 text-emerald-600 border border-emerald-200 shadow-sm" 
              : "bg-slate-50 text-slate-400 border border-slate-200"
          )}>
            <div className={cn("h-2 w-2 rounded-full", isLive ? "bg-emerald-500 animate-pulse" : "bg-slate-300")} />
            {isLive ? (isRtl ? "بث مباشر نشط" : "Live Stream Active") : (isRtl ? "أوفلاين" : "Offline")}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Main Table Container */}
          <div className="lg:col-span-2 space-y-6">
            {analytics && (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {[
                  {
                    label: isRtl ? "عمليات التدقيق 7 أيام" : "7-Day Audits",
                    value: analytics.overview.recentAuditCount,
                  },
                  {
                    label: isRtl ? "متوسط زمن المساعد" : "Avg Assistant Latency",
                    value: `${Math.round(analytics.overview.averageAssistantLatencyMs)} ms`,
                  },
                  {
                    label: isRtl ? "التعارضات المفتوحة" : "Open Conflicts",
                    value: analytics.overview.openConflicts,
                  },
                ].map((item) => (
                  <div
                    key={item.label}
                    className="rounded-xl border border-border bg-surface px-4 py-3 shadow-sm"
                  >
                    <p className="text-[11px] uppercase tracking-widest text-slate-400">{item.label}</p>
                    <p className="mt-2 text-2xl font-bold text-slate-900">{item.value}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-4 bg-surface p-4 rounded-xl border border-border shadow-sm">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={isRtl ? "بحث بالمستخدم أو الإجراء…" : "Search by actor or action…"}
                  className="w-full rounded-lg border border-border bg-slate-50 py-2 ps-9 pe-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200 transition-all"
                />
              </div>

              <div className="flex gap-1 bg-slate-100 p-1 rounded-lg">
                {(["all", "success", "failure"] as const).map((f) => (
                  <button
                    key={f}
                    onClick={() => setFilter(f)}
                    className={cn(
                      "px-3 py-1.5 text-xs font-medium rounded-md transition-all",
                      filter === f
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-900"
                    )}
                  >
                    {f === "all"
                      ? isRtl ? "الكل"    : "All"
                      : f === "success"
                      ? isRtl ? "ناجح"    : "Success"
                      : isRtl ? "فشل"     : "Failure"}
                  </button>
                ))}
              </div>
            </div>

            {failureCount > 0 && (
              <div className="flex items-center gap-3 rounded-xl border border-red-100 bg-red-50/50 p-4">
                <ShieldAlert className="h-5 w-5 text-red-600" />
                <div>
                  <p className="text-sm font-bold text-red-900">
                    {failureCount} critical {failureCount === 1 ? "event" : "events"} noted
                  </p>
                  <p className="text-xs text-red-700">Please review recent failures in the audit trail.</p>
                </div>
              </div>
            )}

            <div className="rounded-xl border border-border bg-surface overflow-hidden shadow-sm">
              {loading ? (
                <div className="p-8 text-center text-slate-400 italic">
                  {isRtl ? "جارٍ تحميل سجلات التدقيق..." : "Loading historical trail..."}
                </div>
              ) : (
                <DataTable columns={COLUMNS} data={filtered} rowKey="id" pageSize={10} />
              )}
            </div>
          </div>

          {/* Real-time Side Panel (Terminal) */}
          <div className="flex flex-col rounded-xl border border-slate-700 bg-[#0c1117] shadow-xl overflow-hidden min-h-[500px] lg:h-[calc(100vh-14rem)] ring-1 ring-white/5">
            <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900/50 px-4 py-3">
              <div className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-emerald-400" />
                <h2 className="text-[10px] font-bold uppercase tracking-[0.2em] text-slate-400">
                  {isRtl ? "وحدة تحكم النظام" : "System Console"}
                </h2>
              </div>
              <Activity className={cn("h-3 w-3", isLive ? "text-emerald-500" : "text-slate-700")} />
            </div>
            
            <div 
              ref={scrollRef}
              className="flex-1 overflow-y-auto p-4 font-mono text-[11px] leading-relaxed space-y-1.5 custom-scrollbar selection:bg-emerald-500/30"
            >
              {liveLogs.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center text-slate-600 gap-2 opacity-50">
                  <Zap className="h-5 w-5 animate-pulse" />
                  <span className="text-[10px] uppercase tracking-widest">{isRtl ? "في انتظار البيانات" : "Listening for data..."}</span>
                </div>
              ) : (
                liveLogs.map((log) => (
                  <div key={log.id} className="group flex gap-3 animate-in fade-in slide-in-from-left-2 duration-300">
                    <span className="shrink-0 text-slate-600 tabular-nums">[{log.timestamp}]</span>
                    <span className={cn(
                      "break-all transition-colors",
                      log.type === "audit" ? "text-amber-300 font-semibold" :
                      log.level === "ERROR" ? "text-red-400" :
                      log.level === "WARNING" ? "text-orange-300" :
                      "text-slate-400 group-hover:text-slate-200"
                    )}>
                      {log.content}
                    </span>
                  </div>
                ))
              )}
            </div>
            
            <div className="border-t border-slate-800 bg-slate-900/30 px-4 py-2 flex items-center justify-between">
              <span className="text-[9px] font-mono text-slate-600 uppercase tracking-tighter">
                {liveLogs.length} events buffered
              </span>
              <button 
                onClick={() => setLiveLogs([])}
                className="text-[9px] font-bold text-slate-500 hover:text-white transition-colors flex items-center gap-1"
              >
                {isRtl ? "تفريغ" : "Flush"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
