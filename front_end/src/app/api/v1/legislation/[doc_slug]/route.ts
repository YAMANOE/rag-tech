<<<<<<< HEAD
import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";
=======
import { readFile } from "node:fs/promises";
import path from "node:path";

import { NextRequest, NextResponse } from "next/server";
>>>>>>> origin/khaled


type StructuredSection = {
  section_id?: string;
  section_label?: string;
  normalized_text?: string;
};

type StructuredDoc = {
  doc_slug?: string;
  document?: {
    doc_id?: string;
    title_ar?: string;
    title_en?: string | null;
  };
  sections?: StructuredSection[];
};

export async function GET(
<<<<<<< HEAD
  request: NextRequest,
  context: { params: { doc_slug: string } },
) {
  return proxyRequest(
    request,
    `/api/v1/legislation/${encodeURIComponent(context.params.doc_slug)}`,
  );
=======
  req: NextRequest,
  { params }: { params: { doc_slug: string } }
) {
  try {
    const authHeader = req.headers.get("authorization") ?? "";
    const upstream = await fetch(
      `${BACKEND}/api/v1/legislation/${encodeURIComponent(params.doc_slug)}`,
      {
        cache: "no-store",
        headers: {
          Authorization: authHeader,
        },
      }
    );

    if (upstream.ok) {
      const data = await upstream.json();
      if (data && Array.isArray(data.sections) && data.sections.length > 0) {
        return NextResponse.json(data, { status: upstream.status });
      }
    }

    const structuredPath = path.resolve(
      process.cwd(),
      "..",
      "extracting_data",
      "data",
      "structured",
      "docs",
      `${params.doc_slug}.json`,
    );

    const raw = await readFile(structuredPath, "utf-8");
    const parsed = JSON.parse(raw) as StructuredDoc;
    const sections = Array.isArray(parsed.sections) ? parsed.sections : [];

    return NextResponse.json(
      {
        doc_slug: String(parsed.doc_slug ?? params.doc_slug),
        doc_id: String(parsed.document?.doc_id ?? ""),
        title_ar: String(parsed.document?.title_ar ?? ""),
        title_en: String(parsed.document?.title_en ?? parsed.document?.title_ar ?? ""),
        sections: sections.map((section) => ({
          section_id: String(section.section_id ?? ""),
          section_label: String(section.section_label ?? ""),
          normalized_text: String(section.normalized_text ?? ""),
        })),
      },
      { status: 200 },
    );
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 503 });
  }
>>>>>>> origin/khaled
}
