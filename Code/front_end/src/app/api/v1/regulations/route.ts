import { readFile } from "node:fs/promises";
import path from "node:path";

import { NextRequest } from "next/server";

import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";
import type { Regulation } from "@/types/api";

type IndexDocument = {
  doc_slug?: string;
  title_ar?: string;
  title_en?: string;
  doc_type?: string;
  publication_date?: string | null;
  status?: string;
  status_normalized?: string;
  primary_topic_ar?: string | null;
  relationship_count?: number;
  source_url?: string;
};

type StructuredIndex = {
  documents?: IndexDocument[];
};

function mapStatus(rawStatus: string): Regulation["status"] {
  const normalized = rawStatus.toLowerCase();
  if (normalized.includes("repeal")) return "repealed";
  if (normalized.includes("amend") || normalized.includes("supersed")) return "superseded";
  if (normalized.includes("draft")) return "draft";
  return "active";
}

function toRegulation(item: IndexDocument): Regulation {
  const sourceStatus = String(item.status_normalized ?? item.status ?? "active");
  const status = mapStatus(sourceStatus);
  const titleAr = String(item.title_ar ?? "").trim() || "—";
  const titleEn = String(item.title_en ?? "").trim() || titleAr;

  return {
    id: String(item.doc_slug ?? "unknown-document"),
    titleAr,
    titleEn,
    status,
    category: String(item.primary_topic_ar ?? item.doc_type ?? "General"),
    publishedAt: String(item.publication_date ?? ""),
    sourceUrl: item.source_url,
    conflictCount: Number(item.relationship_count ?? 0),
  };
}

export async function GET(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);
    if (!user.permissions.includes("regulation.read")) return fail("Forbidden.", 403);

    const indexPath = path.resolve(
      process.cwd(),
      "..",
      "extracting_data",
      "data",
      "structured",
      "documents_index.json",
    );

    const raw = await readFile(indexPath, "utf-8");
    const parsed = JSON.parse(raw) as StructuredIndex;
    const docs = Array.isArray(parsed.documents) ? parsed.documents : [];

    const items = docs
      .map(toRegulation)
      .sort((left, right) => right.publishedAt.localeCompare(left.publishedAt));

    return ok({ items, total: items.length });
  } catch {
    return fail("Unable to load regulations.", 500);
  }
}
