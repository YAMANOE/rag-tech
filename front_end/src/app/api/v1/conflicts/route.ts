import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(request: NextRequest) {
  const query = request.nextUrl.search;
  return proxyRequest(request, `/api/v1/conflicts${query}`);
}


export async function POST(request: NextRequest) {
  return proxyRequest(request, "/api/v1/conflicts/rebuild");
}
