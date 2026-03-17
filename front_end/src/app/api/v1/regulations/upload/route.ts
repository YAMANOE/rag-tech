import { NextRequest } from "next/server";

import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

const NQGL_UPLOAD_API_URL =
  process.env.NQGL_UPLOAD_API_URL
  ?? process.env.NQGL_CHAT_API_URL?.replace("/api/v1/chat", "/api/v1/regulations/upload")
  ?? "http://127.0.0.1:8001/api/v1/regulations/upload";

export async function POST(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);
    if (!user.permissions.includes("regulation.upload")) return fail("Forbidden.", 403);

    // Forward the multipart form data to the nGQL backend
    const formData = await request.formData();
    const file = formData.get("file");

    if (!file || !(file instanceof File)) {
      return fail("No file provided.", 400);
    }

    // Build a new FormData to forward
    const backendFormData = new FormData();
    backendFormData.append("file", file);

    const backendResponse = await fetch(NQGL_UPLOAD_API_URL, {
      method: "POST",
      body: backendFormData,
    });

    if (!backendResponse.ok) {
      const errorText = await backendResponse.text();
      return fail(errorText || "Upload processing failed.", backendResponse.status);
    }

    const result = await backendResponse.json();

    return ok(result);
  } catch {
    return fail("Unable to process file upload.", 500);
  }
}
