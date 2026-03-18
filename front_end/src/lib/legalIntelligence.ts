export type JsonRecord = Record<string, unknown>;

export function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function asRecord(value: unknown): JsonRecord {
  return isRecord(value) ? value : {};
}

export function asArray<T = JsonRecord>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

export function asString(value: unknown, fallback = "—"): string {
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed ? trimmed : fallback;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return fallback;
}

export function asNumber(value: unknown, fallback = 0): number {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string") {
    const normalized = value.trim();
    if (!normalized) {
      return fallback;
    }
    const parsed = Number(normalized);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return fallback;
}

export function formatNumber(value: unknown, locale = "en-US"): string {
  const numeric = asNumber(value, 0);
  return new Intl.NumberFormat(locale).format(numeric);
}

export function formatPercent(value: unknown, locale = "en-US"): string {
  const ratio = asNumber(value, 0);
  const normalized = ratio > 1 ? ratio / 100 : ratio;
  const bounded = Math.max(0, Math.min(1, normalized));
  return new Intl.NumberFormat(locale, {
    style: "percent",
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }).format(bounded);
}

export function shortText(value: unknown, maxLength = 180): string {
  const text = asString(value, "");
  if (!text) {
    return "—";
  }
  if (text.length <= maxLength) {
    return text;
  }
  return `${text.slice(0, maxLength)}...`;
}

export function formatIsoDate(value: unknown, locale = "en-US"): string {
  const raw = asString(value, "");
  if (!raw) {
    return "—";
  }
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    return raw;
  }
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "2-digit",
  }).format(parsed);
}

export function hasVerifiedValue(value: unknown): boolean {
  if (value === null || value === undefined) return false;
  if (typeof value === "string") return value.trim().length > 0;
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "boolean") return true;
  if (Array.isArray(value)) return value.length > 0;
  if (isRecord(value)) return Object.keys(value).length > 0;
  return false;
}

export function formatVerifiedNumber(
  value: unknown,
  locale = "en-US",
  unavailable = "No verified data available"
): string {
  if (!hasVerifiedValue(value)) return unavailable;
  const parsed = asNumber(value, Number.NaN);
  if (!Number.isFinite(parsed)) return unavailable;
  return new Intl.NumberFormat(locale).format(parsed);
}

export function formatVerifiedPercent(
  value: unknown,
  locale = "en-US",
  unavailable = "No verified data available"
): string {
  if (!hasVerifiedValue(value)) return unavailable;
  const parsed = asNumber(value, Number.NaN);
  if (!Number.isFinite(parsed)) return unavailable;
  const normalized = parsed > 1 ? parsed / 100 : parsed;
  const bounded = Math.max(0, Math.min(1, normalized));
  return new Intl.NumberFormat(locale, {
    style: "percent",
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }).format(bounded);
}
