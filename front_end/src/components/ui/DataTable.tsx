"use client";

/**
 * DataTable.tsx — Generic sortable data table with pagination.
 */

import { useState } from "react";
import { ChevronUp, ChevronDown, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key:       keyof T | string;
  header:    string;
  sortable?: boolean;
  render?:  (value: unknown, row: T) => React.ReactNode;
  className?: string;
}

interface DataTableProps<T extends object> {
  columns:    Column<T>[];
  data:       T[];
  rowKey:     keyof T;
  pageSize?:  number;
  emptyLabel?: string;
  onRowClick?: (row: T) => void;
}

export default function DataTable<T extends object>({
  columns,
  data,
  rowKey,
  pageSize   = 10,
  emptyLabel = "No data available",
  onRowClick,
}: DataTableProps<T>) {
  const [sortKey,  setSortKey]  = useState<string | null>(null);
  const [sortDir,  setSortDir]  = useState<"asc" | "desc">("asc");
  const [page,     setPage]     = useState(1);

  // ── Sort ──────────────────────────────────────────────────────────────────

  const sorted = [...data].sort((a, b) => {
    if (!sortKey) return 0;
    const av = (a as Record<string, unknown>)[sortKey] ?? "";
    const bv = (b as Record<string, unknown>)[sortKey] ?? "";
    const cmp = String(av).localeCompare(String(bv), undefined, { numeric: true });
    return sortDir === "asc" ? cmp : -cmp;
  });

  // ── Paginate ──────────────────────────────────────────────────────────────

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const paginated  = sorted.slice((page - 1) * pageSize, page * pageSize);

  const handleSort = (key: string, sortable?: boolean) => {
    if (!sortable) return;
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
    setPage(1);
  };

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-surface shadow-card">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="border-b border-border bg-surface-subtle">
            <tr>
              {columns.map((col) => (
                <th
                  key={String(col.key)}
                  scope="col"
                  onClick={() => handleSort(String(col.key), col.sortable)}
                  className={cn(
                    "px-4 py-3 text-start text-xs font-semibold uppercase tracking-wider text-slate-500",
                    col.sortable && "cursor-pointer select-none hover:text-brand-700",
                    col.className
                  )}
                >
                  <span className="flex items-center gap-1">
                    {col.header}
                    {col.sortable && (
                      <SortIcon
                        active={sortKey === col.key}
                        direction={sortDir}
                      />
                    )}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {paginated.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="py-10 text-center text-slate-400"
                >
                  {emptyLabel}
                </td>
              </tr>
            ) : (
              paginated.map((row) => (
                <tr
                  key={String((row as Record<string, unknown>)[String(rowKey)])}
                  role={onRowClick ? "button" : undefined}
                  tabIndex={onRowClick ? 0 : undefined}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            onRowClick(row);
                          }
                        }
                      : undefined
                  }
                  className={cn(
                    "transition-colors",
                    onRowClick && "cursor-pointer hover:bg-slate-50 focus-visible:bg-slate-50 focus-visible:outline-none"
                  )}
                >
                  {columns.map((col) => {
                    const rawVal = (row as Record<string, unknown>)[String(col.key)];
                    return (
                      <td
                        key={String(col.key)}
                        className={cn("px-4 py-3 text-slate-700", col.className)}
                      >
                        {col.render
                          ? col.render(rawVal, row)
                          : String(rawVal ?? "—")}
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* ── Pagination ──────────────────────────────────────────────────── */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-border px-4 py-3">
          <p className="text-xs text-slate-500">
            Page {page} of {totalPages} &mdash; {sorted.length} records
          </p>
          <div className="flex gap-1">
            <PagBtn
              label="← Prev"
              disabled={page === 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            />
            <PagBtn
              label="Next →"
              disabled={page === totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function SortIcon({
  active,
  direction,
}: {
  active:    boolean;
  direction: "asc" | "desc";
}) {
  if (!active) return <ChevronsUpDown className="h-3 w-3 text-slate-400" />;
  return direction === "asc" ? (
    <ChevronUp className="h-3 w-3 text-brand-600" />
  ) : (
    <ChevronDown className="h-3 w-3 text-brand-600" />
  );
}

function PagBtn({
  label,
  disabled,
  onClick,
}: {
  label:    string;
  disabled: boolean;
  onClick:  () => void;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "rounded-md border border-border px-3 py-1 text-xs font-medium transition-colors",
        disabled
          ? "cursor-not-allowed opacity-40"
          : "hover:bg-surface-subtle hover:border-brand-300 text-slate-600"
      )}
    >
      {label}
    </button>
  );
}
