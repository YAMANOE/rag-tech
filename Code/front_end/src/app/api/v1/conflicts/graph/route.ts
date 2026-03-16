import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextRequest } from "next/server";

import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

type IndexedDoc = {
  doc_slug?: string;
  title_ar?: string;
  relationship_count?: number;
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
    const docs = (Array.isArray(parsed.documents) ? parsed.documents : []).slice(0, 40);

    const nodes: Array<{ id: string; label: string; type: "regulation" | "conflict"; val?: number; color?: string }> = [];
    const links: Array<{ source: string; target: string; severity: "critical" | "major" | "minor"; label?: string }> = [];

    for (let index = 0; index < docs.length; index += 1) {
      const doc = docs[index];
      const docId = String(doc.doc_slug ?? `reg-${index + 1}`);
      const relationCount = Number(doc.relationship_count ?? 0);

      nodes.push({
        id: docId,
        label: String(doc.title_ar ?? docId).slice(0, 36),
        type: "regulation",
        val: Math.max(2, relationCount + 2),
        color: "#1d4ed8",
      });

      if (relationCount > 0) {
        const conflictId = `${docId}-conflict`;
        const severity: "critical" | "major" | "minor" =
          relationCount >= 3 ? "critical" : relationCount >= 2 ? "major" : "minor";
        nodes.push({
          id: conflictId,
          label: `Conflict ${index + 1}`,
          type: "conflict",
          val: relationCount + 1,
          color: severity === "critical" ? "#ef4444" : severity === "major" ? "#f97316" : "#eab308",
        });

        links.push({
          source: docId,
          target: conflictId,
          severity,
          label: `relationships: ${relationCount}`,
        });

        const nextDoc = docs[(index + 1) % docs.length];
        if (nextDoc) {
          links.push({
            source: conflictId,
            target: String(nextDoc.doc_slug ?? `reg-${index + 2}`),
            severity,
          });
        }
      }
    }

    return ok({ nodes, links });
  } catch {
    return fail("Unable to load conflict graph.", 500);
  }
}
