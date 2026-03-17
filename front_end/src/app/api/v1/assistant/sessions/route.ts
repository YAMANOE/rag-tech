import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(request: NextRequest) {
  return proxyRequest(request, "/api/v1/assistant/sessions");
}


export async function POST(request: NextRequest) {
<<<<<<< HEAD
  return proxyRequest(request, "/api/v1/assistant/sessions");
=======
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const body = (await request.json().catch(() => ({}))) as { title?: string };
    const title = body.title?.trim() || "";

    const { rows } = await db.query<{ chat_session_id: string }>(
      `
        INSERT INTO authz.chat_sessions (user_id, session_title, metadata)
        VALUES ($1, $2, '{"channel":"web"}'::jsonb)
        RETURNING chat_session_id
      `,
      [user.userId, title],
    );

    return ok({ sessionId: rows[0].chat_session_id }, 201);
  } catch {
    return fail("Unable to create session.", 500);
  }
>>>>>>> origin/khaled
}
