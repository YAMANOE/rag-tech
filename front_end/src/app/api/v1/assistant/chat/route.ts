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
    };

    const latestMessages = await client.query<{
      message_id: string;
      message_role: "user" | "assistant";
      message_text: string;
      created_at: string;
    }>(
      `
        SELECT message_id, message_role, message_text, created_at
        FROM authz.chat_messages
        WHERE chat_session_id = $1 AND user_id = $2
        ORDER BY created_at DESC
        LIMIT 30
      `,
      [sessionId, user.userId],
    );

    const recent = latestMessages.rows;
    const assistantRow =
      recent.find((row) => row.message_role === "assistant" && row.message_text === (aiPayload.reply ?? "")) ??
      recent.find((row) => row.message_role === "assistant");

    const userRow =
      recent.find((row) => row.message_role === "user" && row.message_text === message) ??
      recent.find((row) => row.message_role === "user");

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
      },
      sources: Array.isArray(aiPayload.sources) ? aiPayload.sources : [],
    });
  } catch {
    return fail("Unable to process chat message.", 500);
  } finally {
    client.release();
  }
}
