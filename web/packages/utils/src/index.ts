/** Formatting and input helpers shared by the three apps (spec section 9.5). */

/** Display dates as yyyy/MM/dd, the format the college uses on every screen and document. */
export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return "";
  const d = typeof value === "string" ? parseIsoDate(value) : value;
  if (Number.isNaN(d.getTime())) return "";
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}/${m}/${day}`;
}

export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) return "";
  const d = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(d.getTime())) return "";
  return `${formatDate(d)} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** Date-only ISO strings (2026-03-02) are calendar dates, so parse them in local time, not UTC. */
export function parseIsoDate(value: string): Date {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(value);
}

/** Calendar date to the ISO form the API expects. */
export function toIsoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function addDays(d: Date, days: number): Date {
  const out = new Date(d);
  out.setDate(out.getDate() + days);
  return out;
}

/** Hours are shown with at most two decimals and no trailing zeros: 7.5 h, 8 h. */
export function formatHours(h: number | string | null | undefined): string {
  if (h === null || h === undefined || h === "") return "0 h";
  const n = typeof h === "string" ? Number(h) : h;
  return `${Number(n.toFixed(2))} h`;
}

/** Rand amounts: R 1 234,50 (South African grouping and decimal comma). */
export function formatRand(amount: number | string | null | undefined): string {
  if (amount === null || amount === undefined || amount === "") return "";
  const n = typeof amount === "string" ? Number(amount) : amount;
  const [whole, cents] = Math.abs(n).toFixed(2).split(".");
  const grouped = (whole ?? "0").replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return `${n < 0 ? "-" : ""}R ${grouped},${cents}`;
}

const SA_MOBILE = /^(?:\+27|0)([678]\d{8})$/;

/** Accepts 082 123 4567 or +27 82 123 4567 and returns E.164, or null when invalid. */
export function normaliseMobile(v: string): string | null {
  const digits = v.replace(/[\s()-]/g, "");
  const m = SA_MOBILE.exec(digits);
  return m ? `+27${m[1]}` : null;
}

/** Minutes between two HH:MM times, minus a break, as hours. */
export function hoursBetween(start: string, end: string, breakMinutes = 0): number {
  const toMin = (t: string) => {
    const [h, m] = t.split(":").map(Number);
    return (h ?? 0) * 60 + (m ?? 0);
  };
  const mins = toMin(end) - toMin(start) - breakMinutes;
  return mins > 0 ? Math.round((mins / 60) * 100) / 100 : 0;
}

export function uuid(): string {
  return crypto.randomUUID();
}

/** Monday of the week containing d (logbook periods are Monday to Sunday). */
export function weekStart(d: Date): Date {
  const out = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dow = (out.getDay() + 6) % 7;
  out.setDate(out.getDate() - dow);
  return out;
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

export function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}

/** Marks and percentages: at most two decimals, no trailing zeros (12.5, 40). */
export function num(v: number | string | null | undefined, digits = 2): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "string" ? Number(v) : v;
  if (!Number.isFinite(n)) return "—";
  return String(Math.round(n * 10 ** digits) / 10 ** digits);
}

export function pct(v: number | string | null | undefined, digits = 1): string {
  const s = num(v, digits);
  return s === "—" ? s : `${s}%`;
}

export function formatTime(value: string | Date | null | undefined): string {
  if (!value) return "";
  const d = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(d.getTime())) return "";
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** 5400 -> "1 h 30 min"; 59 -> "59 s". Used for time remaining and time spent. */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "—";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
}

/** Countdown clock: 1:05:09 or 05:09. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${m}:${sec}` : `${m}:${sec}`;
}

/** "3 min ago", "in 2 days". */
export function relative(value: string | Date | null | undefined, now: Date = new Date()): string {
  if (!value) return "";
  const d = typeof value === "string" ? new Date(value) : value;
  const diff = (d.getTime() - now.getTime()) / 1000;
  const abs = Math.abs(diff);
  const unit = abs < 60 ? ["s", 1] : abs < 3600 ? ["min", 60] : abs < 86400 ? ["h", 3600] : ["day", 86400];
  const n = Math.round(abs / (unit[1] as number));
  if (abs < 45) return "just now";
  const label = unit[0] === "day" ? `${n} day${n === 1 ? "" : "s"}` : `${n} ${unit[0]}`;
  return diff < 0 ? `${label} ago` : `in ${label}`;
}

/** Humanise a code: "exam_officer" -> "Exam officer". */
export function human(code: string | null | undefined): string {
  if (!code) return "";
  const s = code.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
