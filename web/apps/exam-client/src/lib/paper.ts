import { API_PREFIX, ApiError, post } from "@assess/api-client";
import { examAuth } from "./auth";

export interface PaperOption { label: string; body_html: string; position: number; fixed_position?: boolean }
export interface PaperItem {
  id: string; position: number; section: string | null; marks: number | string; item_type: string;
  stem_html: string; set_id: string | null; set_title: string | null; set_stimulus: string | null;
  shuffle_options?: boolean; media?: unknown; options: PaperOption[];
  matching?: { left: string[]; right: string[] } | null; blanks?: number | null; units?: string[] | null;
}
export interface Paper {
  format: string; session_id: string; paper_version_id: string; subject: string; assessment: string;
  total_marks: number | string; duration_min: number; instructions_html: string; permitted_tools: string[]; allow_paste: boolean; items: PaperItem[];
}
interface Envelope { alg: string; nonce: string; aad: string; ciphertext: string }

export interface StatusView {
  server_time: string; status: string; session_status: string; ends_at: string | null; remaining_sec: number | null;
  paused: boolean; locked_reason: string | null; hand_raised: boolean; submitted_at: string | null; receipt_ref: string | null;
}
export interface KeyRelease extends StatusView { key: string; alg: string; aad: string; item_order: string[] | null; option_orders: Record<string, string[]> | null }

const b64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

/**
 * Downloads the encrypted paper before the start and checks it against the SHA-256 the server
 * advertises. The paper cannot be read until the key is released at the start time (FR-AP-EX-03).
 */
export async function downloadPackage(sessionId: string): Promise<Envelope> {
  const cacheKey = `assess.exam.pkg.${sessionId}`;
  try {
    const cached = sessionStorage.getItem(cacheKey);
    if (cached) return JSON.parse(cached) as Envelope;
  } catch { /* storage may be blocked */ }
  const token = examAuth.getState().admission?.exam_token;
  let res: Response;
  try {
    res = await fetch(`${API_PREFIX}/exam/sessions/${sessionId}/package`, { headers: { Authorization: `Bearer ${token}` } });
  } catch {
    throw new ApiError({ title: "We could not reach the server", detail: "Check the network cable or ask the invigilator.", status: 0, code: "NETWORK" });
  }
  if (!res.ok) {
    const p = await res.json().catch(() => ({ title: res.statusText, status: res.status }));
    throw new ApiError({ code: "HTTP_" + res.status, ...p });
  }
  const bytes = await res.arrayBuffer();
  const want = res.headers.get("X-Package-SHA256");
  const got = hex(await crypto.subtle.digest("SHA-256", bytes));
  if (want && want.toLowerCase() !== got) {
    throw new ApiError({ title: "The paper did not download correctly", detail: "The integrity check failed. Reload to download it again.", status: 0, code: "PACKAGE_CORRUPT" });
  }
  const text = new TextDecoder().decode(bytes);
  try { sessionStorage.setItem(cacheKey, text); } catch { /* fine without the cache */ }
  return JSON.parse(text) as Envelope;
}

/** AES-256-GCM with the session id as additional data, so a package cannot be replayed into another session. */
export async function decryptPackage(env: Envelope, keyB64: string): Promise<Paper> {
  const key = await crypto.subtle.importKey("raw", b64(keyB64), "AES-GCM", false, ["decrypt"]);
  const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: b64(env.nonce), additionalData: new TextEncoder().encode(env.aad) }, key, b64(env.ciphertext));
  return JSON.parse(new TextDecoder().decode(plain)) as Paper;
}

export const requestKey = (attemptId: string) => post<KeyRelease>(`/exam/attempts/${attemptId}/key`);

/** Apply the candidate's question and option order from the server so neighbours see different layouts. */
export function arrange(paper: Paper, itemOrder: string[] | null, optionOrders: Record<string, string[]> | null): PaperItem[] {
  const byId = new Map(paper.items.map((i) => [i.id, i]));
  const ordered = itemOrder?.length ? itemOrder.map((id) => byId.get(id)).filter((i): i is PaperItem => !!i) : [...paper.items].sort((a, b) => a.position - b.position);
  for (const it of paper.items) if (!ordered.includes(it)) ordered.push(it);
  return ordered.map((it) => {
    const order = optionOrders?.[it.id];
    if (!order?.length) return it;
    const opt = new Map(it.options.map((o) => [o.label, o]));
    const options = order.map((l) => opt.get(l)).filter((o): o is PaperOption => !!o);
    return { ...it, options: options.length === it.options.length ? options : it.options };
  });
}
