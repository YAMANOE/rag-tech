import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(
  request: NextRequest,
  context: { params: { sessionId: string } },
) {
  return proxyRequest(
    request,
    `/api/v1/assistant/sessions/${encodeURIComponent(context.params.sessionId)}/messages`,
  );
}
