import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { fail, ok } from "@/server/http";
import { getRequestUser } from "@/server/auth";

export async function GET(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const { rows } = await db.query<{
      chat_session_id: string;
      session_title: string | null;
      last_message_preview: string | null;
      message_count: number;
      last_activity_at: string;
      started_at: string;
    }>(
      `
        SELECT
          chat_session_id,
          session_title,
          last_message_preview,
          message_count,
          last_activity_at,
          started_at
        FROM authz.chat_sessions
        WHERE user_id = $1
        ORDER BY last_activity_at DESC
      `,
      [user.userId],
    );

    return ok({
      sessions: rows.map((row) => ({
        id: row.chat_session_id,
        title: row.session_title,
        lastMessagePreview: row.last_message_preview,
        messageCount: row.message_count,
        lastActivityAt: row.last_activity_at,
        startedAt: row.started_at,
      })),
    });
  } catch {
    return fail("Unable to load sessions.", 500);
  }
}

export async function POST(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const body = (await request.json().catch(() => ({}))) as { title?: string };
    const title = body.title?.trim() || null;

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
}
