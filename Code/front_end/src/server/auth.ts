import { createHmac, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import type { NextRequest } from "next/server";

import { db } from "@/server/db";
import type { CurrentUser, Permission, Role } from "@/types/auth";

type TokenKind = "access" | "refresh";

type TokenPayload = {
  userId: string;
  email: string;
  tokenType: TokenKind;
  exp: number;
};

type DbUserRecord = {
  user_id: string;
  email: string;
  full_name: string | null;
  roles: string[];
};

const ACCESS_TOKEN_TTL_SECONDS = Number(process.env.ACCESS_TOKEN_TTL_SECONDS ?? "900");
const REFRESH_TOKEN_TTL_SECONDS = Number(process.env.REFRESH_TOKEN_TTL_SECONDS ?? "604800");
const TOKEN_SECRET = process.env.JWT_SECRET ?? "dev-jpip-change-this-secret";

const ROLE_TO_PERMISSIONS: Record<Role, Permission[]> = {
  super_admin: [
    "regulation.read",
    "regulation.upload",
    "regulation.delete",
    "assistant.use",
    "audit.read",
    "admin.users.read",
    "admin.users.write",
    "admin.users.create",
    "admin.users.delete",
    "admin.roles.read",
    "admin.roles.write",
  ],
  admin: [
    "regulation.read",
    "regulation.upload",
    "assistant.use",
    "audit.read",
    "admin.users.read",
  ],
  viewer: ["regulation.read", "assistant.use"],
};

function base64UrlEncode(value: string): string {
  return Buffer.from(value).toString("base64url");
}

function base64UrlDecode(value: string): string {
  return Buffer.from(value, "base64url").toString();
}

function signRaw(payload: string): string {
  return createHmac("sha256", TOKEN_SECRET).update(payload).digest("base64url");
}

function signToken(userId: string, email: string, tokenType: TokenKind, ttlSeconds: number): string {
  const exp = Math.floor(Date.now() / 1000) + ttlSeconds;
  const payload: TokenPayload = { userId, email, tokenType, exp };
  const encodedPayload = base64UrlEncode(JSON.stringify(payload));
  const signature = signRaw(encodedPayload);
  return `${encodedPayload}.${signature}`;
}

export function issueTokens(userId: string, email: string) {
  const accessToken = signToken(userId, email, "access", ACCESS_TOKEN_TTL_SECONDS);
  const refreshToken = signToken(userId, email, "refresh", REFRESH_TOKEN_TTL_SECONDS);

  return {
    accessToken,
    refreshToken,
    expiresIn: ACCESS_TOKEN_TTL_SECONDS,
  };
}

function verifyToken(token: string, expectedType: TokenKind): TokenPayload | null {
  const [encodedPayload, signature] = token.split(".");
  if (!encodedPayload || !signature) return null;

  const expectedSignature = signRaw(encodedPayload);
  const sigBuffer = Buffer.from(signature);
  const expectedBuffer = Buffer.from(expectedSignature);

  if (sigBuffer.length !== expectedBuffer.length) return null;
  if (!timingSafeEqual(sigBuffer, expectedBuffer)) return null;

  try {
    const parsed = JSON.parse(base64UrlDecode(encodedPayload)) as TokenPayload;
    if (parsed.tokenType !== expectedType) return null;
    if (parsed.exp <= Math.floor(Date.now() / 1000)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function verifyRefreshToken(token: string): TokenPayload | null {
  return verifyToken(token, "refresh");
}

export function verifyAccessToken(token: string): TokenPayload | null {
  return verifyToken(token, "access");
}

export function hashPassword(password: string): string {
  const salt = randomBytes(16).toString("hex");
  const hash = scryptSync(password, salt, 64).toString("hex");
  return `scrypt$${salt}$${hash}`;
}

export function verifyPassword(password: string, storedHash: string | null): boolean {
  if (!storedHash) return false;

  const [scheme, salt, hash] = storedHash.split("$");
  if (scheme !== "scrypt" || !salt || !hash) {
    return false;
  }

  const computed = scryptSync(password, salt, 64).toString("hex");
  const hashBuffer = Buffer.from(hash);
  const computedBuffer = Buffer.from(computed);

  if (hashBuffer.length !== computedBuffer.length) return false;
  return timingSafeEqual(hashBuffer, computedBuffer);
}

function normalizeRoles(roles: string[]): Role[] {
  const resolved = new Set<Role>();

  if (roles.includes("super_admin")) resolved.add("super_admin");
  if (roles.includes("admin")) resolved.add("admin");
  if (roles.includes("viewer") || resolved.size === 0) resolved.add("viewer");

  return Array.from(resolved);
}

function resolvePermissions(roles: Role[]): Permission[] {
  const all = new Set<Permission>();
  for (const role of roles) {
    ROLE_TO_PERMISSIONS[role].forEach((permission) => all.add(permission));
  }
  return Array.from(all);
}

export async function findUserByEmail(email: string): Promise<(DbUserRecord & { password_hash: string | null }) | null> {
  const { rows } = await db.query<DbUserRecord & { password_hash: string | null }>(
    `
      SELECT
        u.user_id,
        u.email::text,
        u.full_name,
        u.password_hash,
        COALESCE(
          ARRAY_AGG(DISTINCT r.role_code) FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
          ARRAY[]::text[]
        ) AS roles
      FROM authz.users u
      LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
      LEFT JOIN authz.roles r ON r.role_id = ur.role_id
      WHERE u.email = $1
        AND u.is_active = TRUE
        AND u.is_deleted = FALSE
      GROUP BY u.user_id, u.email, u.full_name, u.password_hash
      LIMIT 1
    `,
    [email],
  );

  return rows[0] ?? null;
}

export async function findUserById(userId: string): Promise<DbUserRecord | null> {
  const { rows } = await db.query<DbUserRecord>(
    `
      SELECT
        u.user_id,
        u.email::text,
        u.full_name,
        COALESCE(
          ARRAY_AGG(DISTINCT r.role_code) FILTER (WHERE ur.revoked_at IS NULL AND r.role_code IS NOT NULL),
          ARRAY[]::text[]
        ) AS roles
      FROM authz.users u
      LEFT JOIN authz.user_roles ur ON ur.user_id = u.user_id
      LEFT JOIN authz.roles r ON r.role_id = ur.role_id
      WHERE u.user_id = $1
        AND u.is_active = TRUE
        AND u.is_deleted = FALSE
      GROUP BY u.user_id, u.email, u.full_name
      LIMIT 1
    `,
    [userId],
  );

  return rows[0] ?? null;
}

export function toCurrentUser(dbUser: DbUserRecord): CurrentUser {
  const roles = normalizeRoles(dbUser.roles);

  return {
    userId: dbUser.user_id,
    email: dbUser.email,
    fullName: dbUser.full_name ?? dbUser.email,
    roles,
    permissions: resolvePermissions(roles),
    preferredLang: "ar",
  };
}

export function extractBearerToken(request: NextRequest): string | null {
  const authHeader = request.headers.get("authorization");
  if (!authHeader?.startsWith("Bearer ")) return null;
  return authHeader.slice("Bearer ".length).trim();
}

export async function getRequestUser(request: NextRequest): Promise<CurrentUser | null> {
  const token = extractBearerToken(request);
  if (!token) return null;

  const payload = verifyAccessToken(token);
  if (!payload) return null;

  const dbUser = await findUserById(payload.userId);
  if (!dbUser) return null;

  return toCurrentUser(dbUser);
}
