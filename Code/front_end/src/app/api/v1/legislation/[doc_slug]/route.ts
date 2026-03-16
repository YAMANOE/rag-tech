import { NextRequest, NextResponse } from "next/server";

const BACKEND = process.env.NQGL_CHAT_API_URL?.replace("/api/v1/chat", "") ?? "http://127.0.0.1:8001";

export async function GET(
  _req: NextRequest,
  { params }: { params: { doc_slug: string } }
) {
  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/legislation/${encodeURIComponent(params.doc_slug)}`,
      { cache: "no-store" }
    );
    const data = await upstream.json();
    return NextResponse.json(data, { status: upstream.status });
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 503 });
  }
}
