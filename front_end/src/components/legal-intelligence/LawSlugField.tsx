"use client";

import { useEffect, useMemo, useState } from "react";
import { listRecentLaws, searchLegislation } from "@/lib/legislationSearch";

type LawOption = {
  slug: string;
  title: string;
  matchType: string;
};

interface LawSlugFieldProps {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  isRtl: boolean;
  placeholderAr?: string;
  placeholderEn?: string;
}

export default function LawSlugField({
  id,
  label,
  value,
  onChange,
  isRtl,
  placeholderAr = "اختر تشريعاً أو اكتب slug",
  placeholderEn = "Pick a law or enter slug",
}: LawSlugFieldProps) {
  const [options, setOptions] = useState<LawOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [recent, setRecent] = useState<{ doc_slug: string; label: string }[]>([]);

  useEffect(() => {
    setRecent(listRecentLaws(6).map((row) => ({ doc_slug: row.doc_slug, label: row.label })));
  }, []);

  useEffect(() => {
    const q = value.trim();
    if (!q) {
      setOptions([]);
      return;
    }
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const matches = await searchLegislation(q, 12);
        if (!active) return;
        setOptions(
          matches.map((row) => ({
            slug: row.doc_slug,
            title: row.title_ar || row.title_en || row.doc_slug,
            matchType: row.match_type,
          }))
        );
      } catch {
        if (active) setOptions([]);
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [value]);

  const datalistId = useMemo(() => `${id}-options`, [id]);

  return (
    <div>
      <label className="mb-1 block text-sm font-semibold text-slate-700">{label}</label>
      <input
        id={id}
        list={datalistId}
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={isRtl ? placeholderAr : placeholderEn}
        className="w-full rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-sm text-slate-800 focus:border-brand-700 focus:outline-none focus:ring-1 focus:ring-brand-700"
      />
      <datalist id={datalistId}>
        {options.map((option) => (
          <option key={option.slug} value={option.slug}>
            {option.title} ({option.matchType})
          </option>
        ))}
      </datalist>
      <p className="mt-1 text-xs text-slate-500">
        {loading
          ? isRtl
            ? "جاري البحث في التشريعات الفعلية..."
            : "Searching real legislation records..."
          : isRtl
          ? options.length > 0
            ? `نتائج مطابقة: ${options.length}`
            : "اكتب اسم القانون أو معرّفه للبحث"
          : options.length > 0
          ? `Matches: ${options.length}`
          : "Type a law title or identifier to search"}
      </p>
      {recent.length > 0 ? (
        <div className="mt-2 flex flex-wrap gap-2">
          {recent.map((row) => (
            <button
              key={row.doc_slug}
              type="button"
              onClick={() => onChange(row.doc_slug)}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-700 hover:bg-slate-100"
            >
              {row.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
