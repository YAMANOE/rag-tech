"use client";

import { api } from "@/lib/api";
import { asArray, asString } from "@/lib/legalIntelligence";

export type LegislationMatch = {
  doc_slug: string;
  title_ar: string;
  title_en: string;
  score: number;
  match_type: string;
};

const RECENT_LAWS_KEY = "recent_laws_v1";

export type RecentLaw = {
  doc_slug: string;
  label: string;
  last_used_at: string;
};

export type LawInputResolution =
  | { status: "resolved"; docSlug: string; matches: LegislationMatch[] }
  | { status: "ambiguous"; matches: LegislationMatch[] }
  | { status: "not_found"; matches: LegislationMatch[] };

export async function searchLegislation(query: string, limit = 20): Promise<LegislationMatch[]> {
  const input = query.trim();
  if (!input) return [];
  const response = await api.legislation.search(input, limit);
  const rows = asArray<Record<string, unknown>>(response.data);
  return rows
    .map((row) => ({
      doc_slug: asString(row.doc_slug, ""),
      title_ar: asString(row.title_ar, ""),
      title_en: asString(row.title_en, ""),
      score: Number(row.score ?? 0),
      match_type: asString(row.match_type, ""),
    }))
    .filter((row) => row.doc_slug);
}

export async function resolveLawInputToSlug(query: string): Promise<string | null> {
  const resolution = await resolveLawInput(query);
  if (resolution.status !== "resolved") return null;
  return resolution.docSlug;
}

export function listRecentLaws(limit = 6): RecentLaw[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(RECENT_LAWS_KEY);
    if (!raw) return [];
    const rows = JSON.parse(raw) as RecentLaw[];
    if (!Array.isArray(rows)) return [];
    return rows
      .filter((row) => row && typeof row.doc_slug === "string")
      .sort((a, b) => String(b.last_used_at).localeCompare(String(a.last_used_at)))
      .slice(0, Math.max(1, limit));
  } catch {
    return [];
  }
}

export function pushRecentLaw(docSlug: string, label?: string): void {
  if (typeof window === "undefined") return;
  const slug = docSlug.trim();
  if (!slug) return;
  const existing = listRecentLaws(20).filter((row) => row.doc_slug !== slug);
  existing.unshift({
    doc_slug: slug,
    label: (label || slug).trim() || slug,
    last_used_at: new Date().toISOString(),
  });
  window.localStorage.setItem(RECENT_LAWS_KEY, JSON.stringify(existing.slice(0, 20)));
}

export async function resolveLawInput(query: string): Promise<LawInputResolution> {
  const matches = await searchLegislation(query, 8);
  if (!matches.length) return { status: "not_found", matches: [] };

  const top = matches[0];
  const topScore = Number(top.score || 0);
  const tiedTop = matches.filter((row) => Number(row.score || 0) === topScore);
  const uniqueTopSlugs = Array.from(new Set(tiedTop.map((row) => row.doc_slug).filter(Boolean)));

  if (uniqueTopSlugs.length > 1 && topScore >= 700) {
    return { status: "ambiguous", matches: tiedTop.slice(0, 5) };
  }

  return {
    status: "resolved",
    docSlug: top.doc_slug,
    matches,
  };
}

export function bestLawDisplayName(match: Partial<LegislationMatch>): string {
  return (match.title_ar || match.title_en || match.doc_slug || "").trim();
}
