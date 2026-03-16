import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function PATCH(
  request: NextRequest,
  context: { params: { userId: string } },
) {
  return proxyRequest(request, `/api/v1/admin/users/${encodeURIComponent(context.params.userId)}`);
}


export async function DELETE(
  request: NextRequest,
  context: { params: { userId: string } },
) {
  return proxyRequest(request, `/api/v1/admin/users/${encodeURIComponent(context.params.userId)}`);
}
