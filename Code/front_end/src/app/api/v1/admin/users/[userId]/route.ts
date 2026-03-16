import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

function canSuperAdmin(actorRoles: string[], actorPermissions: string[]): boolean {
  return actorRoles.includes("super_admin") && actorPermissions.includes("admin.users.write");
}

function canAdminPromote(actorRoles: string[]): boolean {
  return actorRoles.includes("admin") || actorRoles.includes("super_admin");
}

export async function PATCH(
  request: NextRequest,
  context: { params: { userId: string } },
) {
  const client = await db.connect();

  try {
    const actor = await getRequestUser(request);
    if (!actor) return fail("Unauthorized.", 401);

    const userId = context.params.userId;
    const body = (await request.json()) as { role?: "viewer" | "admin" | "super_admin" };
    const nextRole = body.role;

    if (!nextRole) return fail("role is required.", 400);

    await client.query("BEGIN");

    const targetResult = await client.query<{
      user_id: string;
      email: string;
      roles: string[];
      is_deleted: boolean;
    }>(
      `
        SELECT
          u.user_id,
          u.email::text,
          u.is_deleted,
          COALESCE(
            ARRAY_AGG(DISTINCT r.role_code) FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
            ARRAY[]::text[]
          ) AS roles
        FROM authz.users u
        LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
        LEFT JOIN authz.roles r ON r.role_id = ur.role_id
        WHERE u.user_id = $1
        GROUP BY u.user_id, u.email, u.is_deleted
        LIMIT 1
      `,
      [userId],
    );

    if (!targetResult.rowCount) {
      await client.query("ROLLBACK");
      return fail("User not found.", 404);
    }

    const target = targetResult.rows[0];
    if (target.is_deleted) {
      await client.query("ROLLBACK");
      return fail("Cannot update a deleted user.", 400);
    }

    const actorIsSuperAdmin = canSuperAdmin(actor.roles, actor.permissions);
    const actorCanPromote = canAdminPromote(actor.roles);

    if (!actorCanPromote) {
      await client.query("ROLLBACK");
      return fail("Forbidden.", 403);
    }

    if (!actorIsSuperAdmin) {
      if (nextRole !== "admin") {
        await client.query("ROLLBACK");
        return fail("Admins can only promote users to admin.", 403);
      }

      if (target.roles.includes("super_admin")) {
        await client.query("ROLLBACK");
        return fail("Admins cannot modify super admin users.", 403);
      }
    }

    if (actor.userId === userId && nextRole !== "super_admin" && actor.roles.includes("super_admin")) {
      await client.query("ROLLBACK");
      return fail("Super admin cannot demote their own account.", 400);
    }

    const roleIdResult = await client.query<{ role_id: number }>(
      "SELECT role_id FROM authz.roles WHERE role_code = $1 LIMIT 1",
      [nextRole],
    );

    if (!roleIdResult.rowCount) {
      await client.query("ROLLBACK");
      return fail("Target role is not configured.", 500);
    }

    await client.query(
      `
        UPDATE authz.user_roles
        SET revoked_at = NOW(), revoked_by = $2
        WHERE user_id = $1 AND revoked_at IS NULL
      `,
      [userId, actor.userId],
    );

    await client.query(
      `
        INSERT INTO authz.user_roles (user_id, role_id, assigned_by, assignment_reason)
        VALUES ($1, $2, $3, 'Role updated from admin panel')
      `,
      [userId, roleIdResult.rows[0].role_id, actor.userId],
    );

    await client.query(
      "UPDATE authz.users SET updated_by = $2 WHERE user_id = $1",
      [userId, actor.userId],
    );

    await client.query("COMMIT");
    return ok({ success: true });
  } catch {
    await client.query("ROLLBACK");
    return fail("Unable to update user role.", 500);
  } finally {
    client.release();
  }
}

export async function DELETE(
  request: NextRequest,
  context: { params: { userId: string } },
) {
  const client = await db.connect();

  try {
    const actor = await getRequestUser(request);
    if (!actor) return fail("Unauthorized.", 401);

    const actorIsSuperAdmin = canSuperAdmin(actor.roles, actor.permissions);
    if (!actorIsSuperAdmin) return fail("Only super admin can delete users.", 403);

    const userId = context.params.userId;

    if (actor.userId === userId) {
      return fail("You cannot delete your own super admin account.", 400);
    }

    await client.query("BEGIN");

    const targetResult = await client.query<{ is_deleted: boolean }>(
      "SELECT is_deleted FROM authz.users WHERE user_id = $1 LIMIT 1",
      [userId],
    );

    if (!targetResult.rowCount) {
      await client.query("ROLLBACK");
      return fail("User not found.", 404);
    }

    if (targetResult.rows[0].is_deleted) {
      await client.query("ROLLBACK");
      return fail("User is already deleted.", 400);
    }

    await client.query(
      `
        UPDATE authz.user_roles
        SET revoked_at = NOW(), revoked_by = $2
        WHERE user_id = $1 AND revoked_at IS NULL
      `,
      [userId, actor.userId],
    );

    await client.query(
      `
        UPDATE authz.users
        SET
          is_active = FALSE,
          is_deleted = TRUE,
          deleted_at = NOW(),
          deleted_by = $2,
          deletion_reason = 'Deleted from super admin panel',
          updated_by = $2
        WHERE user_id = $1
      `,
      [userId, actor.userId],
    );

    await client.query("COMMIT");
    return ok({ success: true });
  } catch {
    await client.query("ROLLBACK");
    return fail("Unable to delete user.", 500);
  } finally {
    client.release();
  }
}
