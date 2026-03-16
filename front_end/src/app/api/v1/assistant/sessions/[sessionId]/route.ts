import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { fail, ok } from "@/server/http";
import { getRequestUser } from "@/server/auth";

export async function DELETE(
  request: NextRequest,
  context: { params: { sessionId: string } },
) {
  const client = await db.connect();

  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    const sessionId = context.params.sessionId;

    await client.query("BEGIN");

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
      await client.query("ROLLBACK");
      return fail("Session not found.", 404);
    }

    await client.query(
      `
        DELETE FROM authz.chat_messages
        WHERE chat_session_id = $1 AND user_id = $2
      `,
      [sessionId, user.userId],
    );

    await client.query(
      `
        DELETE FROM authz.chat_sessions
        WHERE chat_session_id = $1 AND user_id = $2
      `,
      [sessionId, user.userId],
    );

    await client.query("COMMIT");
    return ok({ success: true });
  } catch {
    await client.query("ROLLBACK");
    return fail("Unable to delete session.", 500);
  } finally {
    client.release();
  }
}
