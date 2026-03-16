import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

export async function GET(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);
    if (!user.permissions.includes("audit.read")) return fail("Forbidden.", 403);

    const { rows } = await db.query<{
      audit_log_id: number;
      actor_email: string | null;
      action_code: string;
      entity_type: string;
      entity_id: string;
      ip_address: string | null;
      outcome: string;
      details: Record<string, unknown> | null;
      event_timestamp: string;
    }>(
      `
        SELECT
          audit_log_id,
          actor_email::text,
          action_code,
          entity_type,
          entity_id,
          ip_address::text,
          outcome,
          details,
          event_timestamp
        FROM authz.audit_logs
        ORDER BY event_timestamp DESC
        LIMIT 500
      `,
    );

    const logs = rows.map((row) => ({
      id: String(row.audit_log_id),
      actorEmail: row.actor_email ?? "system",
      actionCode: row.action_code,
      resourceType: row.entity_type,
      resourceId: row.entity_id,
      ipAddress: row.ip_address ?? "-",
      outcome: row.outcome === "success" ? "success" : "failure",
      metadata: row.details ?? {},
      createdAt: row.event_timestamp,
    }));

    return ok({ logs, total: logs.length });
  } catch {
    return fail("Unable to load audit logs.", 500);
  }
}
