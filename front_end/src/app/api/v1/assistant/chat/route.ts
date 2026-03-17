import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { fail, ok } from "@/server/http";
import { getRequestUser } from "@/server/auth";

const NQGL_CHAT_API_URL =
  process.env.NQGL_CHAT_API_URL ?? "http://127.0.0.1:8001/api/v1/chat";

export async function POST(request: NextRequest) {
  const client = await db.connect();

  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const body = (await request.json()) as { sessionId?: string; message?: string };
    const sessionId = body.sessionId ?? "";
    const message = body.message?.trim() ?? "";

    if (!sessionId || !message) {
      return fail("sessionId and message are required.", 400);
    }

    const ownedSession = await client.query<{ chat_session_id: string }>(
      `
        SELECT chat_session_id
        FROM authz.chat_sessions
        WHERE chat_session_id = $1 AND user_id = $2
        LIMIT 1
      `,
      [sessionId, user.userId],
    );

    if (!ownedSession.rowCount) {
      return fail("Session not found.", 404);
    }

    const aiResponse = await fetch(NQGL_CHAT_API_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: request.headers.get("authorization") ?? "",
      },
      body: JSON.stringify({
        user_id: user.userId,
        session_id: sessionId,
        message,
        history: [],
      }),
    });

    if (!aiResponse.ok) {
      const detail = await aiResponse.text();
      return fail(detail || "Unable to reach AI backend.", 502);
    }

    const aiPayload = (await aiResponse.json()) as {
      reply?: string;
      sources?: string[];
      resources?: Array<{
        doc_slug?: string;
        section_label?: string;
        excerpt?: string;
      }>;
      session_title?: string;
    };

    const references = Array.isArray(aiPayload.resources)
      ? aiPayload.resources
          .filter((item) => item && typeof item.doc_slug === "string" && item.doc_slug.trim())
          .map((item, idx) => ({
            id: `${item.doc_slug ?? "doc"}-${idx}`,
            titleAr: String(item.doc_slug ?? ""),
            titleEn: String(item.doc_slug ?? ""),
            excerpt: String(item.excerpt ?? ""),
            docSlug: String(item.doc_slug ?? ""),
            sectionLabel: String(item.section_label ?? ""),
          }))
      : [];

    const latestExchange = await client.query<{
      message_id: string;
      message_role: "user" | "assistant";
      message_text: string;
      created_at: string;
    }>(
      `
        SELECT message_id, message_role, message_text, created_at
        FROM authz.chat_messages
        WHERE chat_session_id = $1 AND user_id = $2
        ORDER BY created_at DESC, message_id DESC
        LIMIT 2
      `,
      [sessionId, user.userId],
    );

    const recent = [...latestExchange.rows].reverse();
    const userRow = recent.find((row) => row.message_role === "user");
    const assistantRow = recent.find((row) => row.message_role === "assistant");

    return ok({
      userMessage: {
        id: userRow?.message_id ?? "",
        role: "user",
        content: message,
        timestamp: userRow?.created_at ?? new Date().toISOString(),
      },
      assistantMessage: {
        id: assistantRow?.message_id ?? "",
        role: "assistant",
        content: aiPayload.reply ?? "",
        timestamp: assistantRow?.created_at ?? new Date().toISOString(),
        references,
      },
      sessionTitle: aiPayload.session_title ?? null,
      sources: Array.isArray(aiPayload.sources) ? aiPayload.sources : [],
    });
  } catch {
    return fail("Unable to process chat message.", 500);
  } finally {
    client.release();
  }
}
