import { NextRequest, NextResponse } from "next/server";


const BACKEND_ORIGIN =
  process.env.API_INTERNAL_ORIGIN ??
  process.env.NQGL_CHAT_API_URL?.replace("/api/v1/chat", "") ??
  "http://127.0.0.1:8001";


export async function proxyRequest(request: NextRequest, path: string): Promise<NextResponse> {
  const url = new URL(path, BACKEND_ORIGIN);
  if (!url.search) {
    url.search = request.nextUrl.search;
  }
  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.set("x-forwarded-host", request.headers.get("host") ?? "");
  headers.set("x-forwarded-proto", request.nextUrl.protocol.replace(":", ""));

  const upstream = await fetch(url, {
    method: request.method,
    headers,
    body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
    // Node.js fetch requires duplex for streamed request bodies.
    // @ts-expect-error duplex is a Node extension.
    duplex: "half",
    cache: "no-store",
  });

  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.delete("content-encoding");
  responseHeaders.delete("content-length");
  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}
