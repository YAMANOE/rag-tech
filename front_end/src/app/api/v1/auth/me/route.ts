import { NextRequest } from "next/server";

import { getRequestUser } from "@/server/auth";
import { fail, ok } from "@/server/http";

export async function GET(request: NextRequest) {
  const user = await getRequestUser(request);
  if (!user) return fail("Unauthorized.", 401);
  return ok({ user });
}
