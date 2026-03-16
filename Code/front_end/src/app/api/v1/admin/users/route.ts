import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { getRequestUser, hashPassword } from "@/server/auth";
import { fail, ok } from "@/server/http";

export async function GET(request: NextRequest) {
  try {
    const user = await getRequestUser(request);
    if (!user) return fail("Unauthorized.", 401);

    if (!user.permissions.includes("admin.users.read")) {
      return fail("Forbidden.", 403);
    }

    const { rows } = await db.query<{
      user_id: string;
      email: string;
      full_name: string | null;
      roles: string[];
      is_active: boolean;
      created_at: string;
      last_login_at: string | null;
    }>(
      `
        SELECT
          u.user_id,
          u.email::text,
          u.full_name,
          u.is_active,
          u.created_at,
          u.last_login_at,
          COALESCE(
            ARRAY_AGG(DISTINCT r.role_code) FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
            ARRAY[]::text[]
          ) AS roles
        FROM authz.users u
        LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
        LEFT JOIN authz.roles r ON r.role_id = ur.role_id
        WHERE u.is_deleted = FALSE
        GROUP BY u.user_id, u.email, u.full_name, u.is_active, u.created_at, u.last_login_at
        ORDER BY u.created_at DESC
      `,
    );

    return ok({
      users: rows.map((row) => ({
        userId: row.user_id,
        email: row.email,
        fullName: row.full_name ?? row.email,
        roles: row.roles,
        isActive: row.is_active,
        createdAt: row.created_at,
        lastLogin: row.last_login_at,
      })),
    });
  } catch {
    return fail("Unable to load users.", 500);
  }
}

export async function POST(request: NextRequest) {
  const client = await db.connect();

  try {
    const actor = await getRequestUser(request);
    if (!actor) return fail("Unauthorized.", 401);

    if (!actor.roles.includes("super_admin") || !actor.permissions.includes("admin.users.write")) {
      return fail("Only super admin can create admin/viewer users.", 403);
    }

    const body = (await request.json()) as {
      fullName?: string;
      email?: string;
      password?: string;
      role?: "admin" | "viewer";
    };

    const fullName = body.fullName?.trim();
    const email = body.email?.trim().toLowerCase();
    const password = body.password ?? "";
    const role = body.role === "viewer" ? "viewer" : "admin";

    if (!fullName || !email || password.length < 8) {
      return fail("fullName, email, and password (8+ chars) are required.", 400);
    }

    await client.query("BEGIN");

    const existing = await client.query<{ user_id: string }>(
      "SELECT user_id FROM authz.users WHERE email = $1 LIMIT 1",
      [email],
    );

    if (existing.rowCount) {
      await client.query("ROLLBACK");
      return fail("This email is already registered.", 409);
    }

    const userInsert = await client.query<{ user_id: string }>(
      `
        INSERT INTO authz.users (email, password_hash, full_name, email_verified_at, created_by, updated_by)
        VALUES ($1, $2, $3, NOW(), $4, $4)
        RETURNING user_id
      `,
      [email, hashPassword(password), fullName, actor.userId],
    );

    const roleResult = await client.query<{ role_id: number }>(
      "SELECT role_id FROM authz.roles WHERE role_code = $1 LIMIT 1",
      [role],
    );

    if (!roleResult.rowCount) {
      await client.query("ROLLBACK");
      return fail(`Role ${role} is not configured in the database.`, 500);
    }

    await client.query(
      `
        INSERT INTO authz.user_roles (user_id, role_id, assigned_by, assignment_reason)
        VALUES ($1, $2, $3, 'Created by super admin')
      `,
      [userInsert.rows[0].user_id, roleResult.rows[0].role_id, actor.userId],
    );

    await client.query("COMMIT");

    return ok({ success: true }, 201);
  } catch {
    await client.query("ROLLBACK");
    return fail("Unable to create user.", 500);
  } finally {
    client.release();
  }
}
