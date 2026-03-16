import { NextRequest, NextResponse } from "next/server";

const BACKEND = process.env.NQGL_CHAT_API_URL?.replace("/api/v1/chat", "") ?? "http://127.0.0.1:8001";

export async function GET(_req: NextRequest) {
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/legislation`, {
      cache: "no-store",
    });
    const data = await upstream.json();
    return NextResponse.json(data, { status: upstream.status });
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 503 });
  }
}
