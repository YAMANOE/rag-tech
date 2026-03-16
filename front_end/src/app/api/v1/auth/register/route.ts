import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { hashPassword } from "@/server/auth";
import { fail, ok } from "@/server/http";

export async function POST(request: NextRequest) {
  const client = await db.connect();

  try {
    const body = (await request.json()) as {
      fullName?: string;
      email?: string;
      password?: string;
    };

    const fullName = body.fullName?.trim();
    const email = body.email?.trim().toLowerCase();
    const password = body.password ?? "";

    if (!fullName || !email || password.length < 8) {
      return fail("Full name, valid email, and password (8+ chars) are required.", 400);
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
        INSERT INTO authz.users (email, password_hash, full_name, email_verified_at)
        VALUES ($1, $2, $3, NOW())
        RETURNING user_id
      `,
      [email, hashPassword(password), fullName],
    );

    const roleResult = await client.query<{ role_id: number }>(
      "SELECT role_id FROM authz.roles WHERE role_code = 'viewer' LIMIT 1",
    );

    if (!roleResult.rowCount) {
      await client.query("ROLLBACK");
      return fail("Viewer role is not configured in the database.", 500);
    }

    await client.query(
      `
        INSERT INTO authz.user_roles (user_id, role_id, assignment_reason)
        VALUES ($1, $2, 'Self-service sign up')
      `,
      [userInsert.rows[0].user_id, roleResult.rows[0].role_id],
    );

    await client.query("COMMIT");

    return ok({ message: "Account created successfully." }, 201);
  } catch {
    await client.query("ROLLBACK");
    return fail("Unable to create account.", 500);
  } finally {
    client.release();
  }
}
