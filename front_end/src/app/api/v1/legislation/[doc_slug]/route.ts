import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(
  request: NextRequest,
  context: { params: { doc_slug: string } },
) {
  return proxyRequest(
    request,
    `/api/v1/legislation/${encodeURIComponent(context.params.doc_slug)}`,
  );
}
