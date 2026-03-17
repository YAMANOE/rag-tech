import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";

<<<<<<< HEAD
=======
const NQGL_UPLOAD_API_URL =
  process.env.NQGL_UPLOAD_API_URL
  ?? process.env.NQGL_CHAT_API_URL?.replace("/api/v1/chat", "/api/v1/regulations/upload")
  ?? "http://127.0.0.1:8001/api/v1/regulations/upload";
>>>>>>> origin/khaled

export async function POST(request: NextRequest) {
  return proxyRequest(request, "/api/v1/regulations/upload");
}
