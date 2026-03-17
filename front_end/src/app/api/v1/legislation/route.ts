<<<<<<< HEAD
import { NextRequest } from "next/server";
=======
import { readFile } from "node:fs/promises";
import path from "node:path";

import { NextRequest, NextResponse } from "next/server";
>>>>>>> origin/khaled

import { proxyRequest } from "@/server/proxy";

<<<<<<< HEAD

export async function GET(request: NextRequest) {
  return proxyRequest(request, "/api/v1/legislation");
=======
type IndexItem = {
  doc_slug?: string;
  doc_id?: string;
  title_ar?: string;
  title_en?: string | null;
};

type DocumentsIndex = {
  documents?: IndexItem[];
};

export async function GET(_req: NextRequest) {
  try {
    const authHeader = _req.headers.get("authorization") ?? "";
    const upstream = await fetch(`${BACKEND}/api/v1/legislation`, {
      cache: "no-store",
      headers: {
        Authorization: authHeader,
      },
    });
    if (upstream.ok) {
      const data = await upstream.json();
      if (Array.isArray(data) && data.length > 0) {
        return NextResponse.json(data, { status: upstream.status });
      }
    }

    const indexPath = path.resolve(
      process.cwd(),
      "..",
      "extracting_data",
      "data",
      "structured",
      "documents_index.json",
    );
    const raw = await readFile(indexPath, "utf-8");
    const parsed = JSON.parse(raw) as DocumentsIndex;
    const documents = Array.isArray(parsed.documents) ? parsed.documents : [];

    const fallback = documents
      .filter((item) => item.doc_slug)
      .map((item) => ({
        doc_slug: String(item.doc_slug),
        doc_id: String(item.doc_id ?? ""),
        title_ar: String(item.title_ar ?? ""),
        title_en: String(item.title_en ?? item.title_ar ?? ""),
      }));

    return NextResponse.json(fallback, { status: 200 });
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 503 });
  }
>>>>>>> origin/khaled
}
