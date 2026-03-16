import { NextRequest } from "next/server";

import { db } from "@/server/db";
import { fail, ok } from "@/server/http";
import { findUserByEmail, issueTokens, toCurrentUser, verifyPassword } from "@/server/auth";

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as { email?: string; password?: string };
    const email = body.email?.trim().toLowerCase();
    const password = body.password ?? "";

    if (!email || !password) {
      return fail("Email and password are required.", 400);
    }

    const user = await findUserByEmail(email);
    if (!user || !verifyPassword(password, user.password_hash)) {
      return fail("Invalid email or password.", 401);
    }

    await db.query("UPDATE authz.users SET last_login_at = NOW() WHERE user_id = $1", [user.user_id]);

    const currentUser = toCurrentUser(user);
    const tokens = issueTokens(currentUser.userId, currentUser.email);

    return ok({
      accessToken: tokens.accessToken,
      refreshToken: tokens.refreshToken,
      expiresIn: tokens.expiresIn,
      user: currentUser,
    });
  } catch {
    return fail("Unable to login right now.", 500);
  }
}
