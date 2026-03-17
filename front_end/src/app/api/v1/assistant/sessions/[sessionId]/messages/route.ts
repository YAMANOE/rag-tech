import { NextRequest } from "next/server";

import { proxyRequest } from "@/server/proxy";


export async function GET(
  request: NextRequest,
  context: { params: { sessionId: string } },
) {
<<<<<<< HEAD
  return proxyRequest(
    request,
    `/api/v1/assistant/sessions/${encodeURIComponent(context.params.sessionId)}/messages`,
  );
=======
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const sessionId = context.params.sessionId;

    const sessionCheck = await db.query<{ chat_session_id: string }>(
      `
        SELECT chat_session_id
        FROM authz.chat_sessions
        WHERE chat_session_id = $1 AND user_id = $2
        LIMIT 1
      `,
      [sessionId, user.userId],
    );

    if (!sessionCheck.rowCount) {
      return fail("Session not found.", 404);
    }

    const { rows } = await db.query<{
      message_id: string;
      message_role: "user" | "assistant";
      message_text: string;
      created_at: string;
      retrieval_context: { resources?: Array<{ doc_slug?: string; section_label?: string; excerpt?: string }> } | null;
    }>(
      `
        SELECT message_id, message_role, message_text, created_at, retrieval_context
        FROM authz.chat_messages
        WHERE chat_session_id = $1
        ORDER BY created_at ASC, message_id ASC
      `,
      [sessionId],
    );

    return ok({
      messages: rows.map((row) => ({
        id: row.message_id,
        role: row.message_role,
        content: row.message_text,
        timestamp: row.created_at,
        references:
          row.message_role === "assistant" && Array.isArray(row.retrieval_context?.resources)
            ? row.retrieval_context?.resources
                ?.filter((item) => item && typeof item.doc_slug === "string" && item.doc_slug.trim())
                .map((item, idx) => ({
                  id: `${item.doc_slug ?? "doc"}-${idx}`,
                  titleAr: String(item.doc_slug ?? ""),
                  titleEn: String(item.doc_slug ?? ""),
                  excerpt: String(item.excerpt ?? ""),
                  docSlug: String(item.doc_slug ?? ""),
                  sectionLabel: String(item.section_label ?? ""),
                }))
            : [],
      })),
    });
  } catch {
    return fail("Unable to load messages.", 500);
  }
>>>>>>> origin/khaled
}
