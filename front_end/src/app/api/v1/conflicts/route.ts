import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextRequest } from "next/server";

import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

type IndexedDoc = {
  doc_slug?: string;
  title_ar?: string;
  title_en?: string;
  relationship_count?: number;
  publication_date?: string | null;
};

type StructuredIndex = {
  documents?: IndexedDoc[];
};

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

    const candidates = docs.filter((doc) => Number(doc.relationship_count ?? 0) > 0);
    const conflicts = candidates.map((doc, index) => {
      const other = docs[(index + 1) % Math.max(docs.length, 1)] ?? doc;
      const relationCount = Number(doc.relationship_count ?? 0);
      const severity = relationCount >= 3 ? "critical" : relationCount >= 2 ? "major" : "minor";

      return {
        id: `${String(doc.doc_slug ?? "doc")}-cf-${index + 1}`,
        regulation1: {
          id: String(doc.doc_slug ?? "unknown"),
          titleAr: String(doc.title_ar ?? "—"),
          titleEn: String(doc.title_en ?? doc.title_ar ?? "—"),
        },
        regulation2: {
          id: String(other.doc_slug ?? "unknown"),
          titleAr: String(other.title_ar ?? "—"),
          titleEn: String(other.title_en ?? other.title_ar ?? "—"),
        },
        severity,
        status: "open",
        detectedAt: String(doc.publication_date ?? new Date().toISOString()),
        summary: `Potential legal overlap linked by ${relationCount} extracted relationship(s).`,
      };
    });

    return ok({ conflicts, total: conflicts.length });
  } catch {
    return fail("Unable to load conflicts.", 500);
  }
}
