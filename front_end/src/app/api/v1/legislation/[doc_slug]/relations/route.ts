import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(
  request: NextRequest,
  context: { params: { doc_slug: string } },
) {
  const { doc_slug } = context.params;
  return proxyRequest(request, `/api/v1/legislation/${encodeURIComponent(doc_slug)}/relations`);
}
