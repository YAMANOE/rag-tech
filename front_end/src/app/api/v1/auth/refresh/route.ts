import { NextRequest } from "next/server";

import { fail, ok } from "@/server/http";
import { findUserById, issueTokens, toCurrentUser, verifyRefreshToken } from "@/server/auth";

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as { refreshToken?: string };
    const refreshToken = body.refreshToken ?? "";

    if (!refreshToken) {
      return fail("Refresh token is required.", 400);
    }

    const payload = verifyRefreshToken(refreshToken);
    if (!payload) {
      return fail("Invalid refresh token.", 401);
    }

    const dbUser = await findUserById(payload.userId);
    if (!dbUser) {
      return fail("User session no longer exists.", 401);
    }

    const currentUser = toCurrentUser(dbUser);
    const tokens = issueTokens(currentUser.userId, currentUser.email);

    return ok({
      accessToken: tokens.accessToken,
      refreshToken: tokens.refreshToken,
      expiresIn: tokens.expiresIn,
      user: currentUser,
    });
  } catch {
    return fail("Unable to refresh session.", 500);
  }
}
