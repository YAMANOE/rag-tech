import { Pool } from "pg";

type GlobalWithPool = typeof globalThis & {
  __jpipDbPool?: Pool;
};

const globalForPool = globalThis as GlobalWithPool;

function createPool(): Pool {
  return new Pool({
    host: process.env.DB_HOST ?? "127.0.0.1",
    port: Number(process.env.DB_PORT ?? "5432"),
    database: process.env.DB_NAME ?? "regtech_authz",
    user: process.env.DB_USER ?? "regtech_admin",
    password: process.env.DB_PASSWORD ?? "regtech_dev_password",
    max: Number(process.env.DB_MAX_CONNECTIONS ?? "10"),
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 10_000,
  });
}

export const db = globalForPool.__jpipDbPool ?? createPool();

if (process.env.NODE_ENV !== "production") {
  globalForPool.__jpipDbPool = db;
}

export async function ensureChatPartition(targetDate: Date): Promise<void> {
  const utcYear = targetDate.getUTCFullYear();
  const utcMonth = targetDate.getUTCMonth() + 1;
  const partitionSuffix = `${utcYear}_${String(utcMonth).padStart(2, "0")}`;

  const start = new Date(Date.UTC(utcYear, utcMonth - 1, 1, 0, 0, 0));
  const end = new Date(Date.UTC(utcYear, utcMonth, 1, 0, 0, 0));

  const fromValue = start.toISOString().replace(".000Z", "+00");
  const toValue = end.toISOString().replace(".000Z", "+00");

  await db.query(`
    CREATE TABLE IF NOT EXISTS authz.chat_messages_${partitionSuffix}
    PARTITION OF authz.chat_messages
    FOR VALUES FROM ('${fromValue}') TO ('${toValue}')
  `);
}
