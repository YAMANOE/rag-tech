"use client";

/**
 * Conflict Discovery (Graph) page.
 * Uses react-force-graph-2d for the network visualisation.
 * Falls back to a placeholder if the library is not yet installed.
 */

import dynamic          from "next/dynamic";
import { useEffect, useState } from "react";
import { Info } from "lucide-react";

import ProtectedRoute   from "@/components/auth/ProtectedRoute";
import DataTable        from "@/components/ui/DataTable";
import type { Column }    from "@/components/ui/DataTable";
import { useAuth }      from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import type { ConflictGraph, LegalConflict } from "@/types/api";

// Dynamic import avoids SSR crash (react-force-graph requires window)
const ForceGraph2D = dynamic(
  () => import("react-force-graph-2d"),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-96 items-center justify-center rounded-xl border border-border bg-surface-subtle">
        <p className="text-sm text-slate-400">Loading graph engine…</p>
      </div>
    ),
  }
);

const SEVERITY_COLOR: Record<string, string> = {
  critical: "#ef4444",
  major:    "#f97316",
  minor:    "#eab308",
};

const COLUMNS: Column<Record<string, unknown>>[] = [
  { key: "type", header: "Type", sortable: true },
  {
    key: "source", header: "Source",
    render: (v) => String((v as { titleAr?: string; docSlug?: string } | null)?.titleAr ?? (v as { docSlug?: string } | null)?.docSlug ?? "—"),
  },
  {
    key: "target", header: "Target",
    render: (v) => String((v as { titleAr?: string; docSlug?: string } | null)?.titleAr ?? (v as { docSlug?: string } | null)?.docSlug ?? "—"),
  },
  { key: "summary",  header: "Summary",
    render: (v) => <span className="line-clamp-2 text-xs text-slate-600">{String(v)}</span>,
    className: "max-w-xs",
  },
  { key: "severity", header: "Severity", sortable: true,
    render: (v) => <span className={`badge badge-${v}`}>{String(v)}</span>,
  },
  { key: "status", header: "Status", sortable: true,
    render: (v) => {
      const cls: Record<string, string> = {
        open: "badge-open", reviewed: "badge-review", resolved: "badge-resolved", ignored: "badge-draft",
      };
      return <span className={`badge ${cls[String(v)] ?? ""}`}>{String(v).replace("_", " ")}</span>;
    },
  },
  { key: "detectedAt", header: "Detected", sortable: true,
    render: (v) => new Date(String(v)).toLocaleDateString(),
  },
];

export default function ConflictsPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const [conflicts, setConflicts] = useState<LegalConflict[]>([]);
  const [graph, setGraph] = useState<ConflictGraph>({ nodes: [], links: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const [listRes, graphRes] = await Promise.all([
          api.conflicts.list(),
          api.conflicts.graph(),
        ]);

        const listPayload = listRes.data as { conflicts?: LegalConflict[] };
        const graphPayload = graphRes.data as ConflictGraph;

        setConflicts(Array.isArray(listPayload.conflicts) ? listPayload.conflicts : []);
        setGraph({
          nodes: Array.isArray(graphPayload.nodes) ? graphPayload.nodes : [],
          links: Array.isArray(graphPayload.links) ? graphPayload.links : [],
        });
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  // Enrich graph links with colors
  const graphData = {
    nodes: graph.nodes,
    links: graph.links.map((l) => ({
      ...l,
      color: SEVERITY_COLOR[l.severity] ?? "#94a3b8",
    })),
  };

  return (
    <ProtectedRoute requiredPermissions={["conflict.read"]}>
      <div className="space-y-8">
        <div>
          <h1 className="page-title">
            {isRtl ? "اكتشاف التعارضات القانونية" : "Conflict Discovery"}
          </h1>
          <p className="page-subtitle">
            {isRtl
              ? "خريطة التعارضات المكتشفة بواسطة نموذج GraphRAG"
              : "GraphRAG-powered legal conflict map"}
          </p>
        </div>

        {/* Legend */}
        <div className="flex flex-wrap gap-4 rounded-xl border border-border bg-surface p-4 shadow-card">
          <span className="flex items-center gap-2 text-xs">
            <span className="h-3 w-3 rounded-full bg-red-500" /> Critical conflict
          </span>
          <span className="flex items-center gap-2 text-xs">
            <span className="h-3 w-3 rounded-full bg-orange-500" /> Major conflict
          </span>
          <span className="flex items-center gap-2 text-xs">
            <span className="h-3 w-3 rounded-full bg-yellow-400" /> Minor conflict
          </span>
          <span className="flex items-center gap-2 text-xs">
            <span className="h-3 w-3 rounded-full bg-brand-700" /> Regulation node
          </span>
          <div className="ms-auto flex items-center gap-1.5 text-xs text-slate-500">
            <Info className="h-3.5 w-3.5" />
            Powered by react-force-graph-2d / D3.js
          </div>
        </div>

        {/* Graph canvas */}
        <div className="overflow-hidden rounded-xl border border-border bg-slate-950 shadow-card">
          {loading ? (
            <div className="flex h-[420px] items-center justify-center text-sm text-slate-300">Loading conflicts graph…</div>
          ) : (
            <ForceGraph2D
              graphData={graphData}
              nodeLabel="label"
              nodeColor={(n) => (n as { color?: string }).color ?? "#1d4ed8"}
              linkColor={(l) => (l as { color?: string }).color ?? "#94a3b8"}
              linkWidth={2}
              linkDirectionalParticles={2}
              linkDirectionalParticleSpeed={0.004}
              width={typeof window !== "undefined" ? window.innerWidth - 340 : 900}
              height={420}
              backgroundColor="#0f172a"
              nodeCanvasObject={(
                node: { x?: number; y?: number; label?: string; color?: string },
                ctx: CanvasRenderingContext2D,
                globalScale: number
              ) => {
                const label    = node.label ?? "";
                const fontSize = Math.max(10, 14 / globalScale);
                ctx.font       = `${fontSize}px Inter, sans-serif`;
                ctx.fillStyle  = "#ffffff";
                ctx.textAlign  = "center";
                ctx.textBaseline = "middle";
                ctx.beginPath();
                ctx.arc(node.x ?? 0, node.y ?? 0, 8, 0, 2 * Math.PI);
                ctx.fillStyle = node.color ?? "#1d4ed8";
                ctx.fill();
                ctx.fillStyle = "#ffffff";
                ctx.fillText(label, node.x ?? 0, (node.y ?? 0) + 14);
              }}
            />
          )}
        </div>

        {/* Tabular view */}
        <section>
          <h2 className="mb-3 text-base font-semibold text-slate-800">
            {isRtl ? "قائمة التعارضات" : "Conflict List"}
          </h2>
          <DataTable
            columns={COLUMNS}
            data={conflicts as unknown as Record<string, unknown>[]}
            rowKey="id"
            pageSize={10}
          />
        </section>
      </div>
    </ProtectedRoute>
  );
}
