import type { ContestStatus, ReferralStatus } from "@/shared/api/types";

export function fmtDate(value: string | null | undefined, tz = "Asia/Tashkent", withTime = true): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: tz,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(d);
}

/** ISO (UTC) → value for <input type="datetime-local"> in the contest timezone. */
export function toLocalInput(value: string | null | undefined, tz = "Asia/Tashkent"): string {
  if (!value) return "";
  const d = new Date(value);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "00";
  const hour = get("hour") === "24" ? "00" : get("hour");
  return `${get("year")}-${get("month")}-${get("day")}T${hour}:${get("minute")}`;
}

export const fmtNum = (n: number | null | undefined): string => new Intl.NumberFormat("ru-RU").format(n ?? 0);

export const contestStatusLabel: Record<ContestStatus, string> = {
  DRAFT: "Qoralama",
  SCHEDULED: "Rejalashtirilgan",
  ACTIVE: "Faol",
  PAUSED: "To'xtatilgan",
  FINISHED: "Yakunlangan",
  CANCELLED: "Bekor qilingan",
};

export const contestStatusTone: Record<ContestStatus, Tone> = {
  DRAFT: "gray",
  SCHEDULED: "blue",
  ACTIVE: "green",
  PAUSED: "amber",
  FINISHED: "violet",
  CANCELLED: "red",
};

export const referralStatusLabel: Record<ReferralStatus, string> = {
  PENDING: "Kutilmoqda",
  VALID: "Haqiqiy",
  INACTIVE: "Nofaol",
  REJECTED: "Rad etilgan",
};

export const referralStatusTone: Record<ReferralStatus, Tone> = {
  PENDING: "gray",
  VALID: "green",
  INACTIVE: "amber",
  REJECTED: "red",
};

export const participantStatusLabel: Record<string, [string, Tone]> = {
  active: ["Faol", "green"],
  unsubscribed: ["Kanaldan chiqqan", "amber"],
  blocked: ["Bloklangan", "red"],
  awaiting_subscription: ["Obuna kutilmoqda", "gray"],
  awaiting_name: ["Ism kutilmoqda", "gray"],
  awaiting_phone: ["Telefon kutilmoqda", "gray"],
  incomplete: ["To'liq emas", "gray"],
};

export type Tone = "gray" | "blue" | "green" | "amber" | "red" | "violet";

export function displayName(p: { full_name?: string | null; first_name?: string | null; username?: string | null }): string {
  return p.full_name || p.first_name || (p.username ? `@${p.username}` : "Noma'lum");
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase() ?? "")
    .join("");
}

export const TIMEZONES = ["Asia/Tashkent", "Asia/Samarkand", "Asia/Almaty", "Asia/Dubai", "Europe/Moscow", "Europe/Istanbul", "UTC"];
