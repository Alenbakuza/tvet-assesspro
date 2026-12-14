import { put } from "@assess/api-client";
import type { StatusView } from "./paper";

export type Answer = Record<string, unknown> | null;
export interface LocalResponse { answer: Answer; flagged: boolean; revision: number; time_spent_sec: number; dirty: boolean }
export type ResponseMap = Record<string, LocalResponse>;

const keyFor = (attemptId: string) => `assess.exam.responses.${attemptId}`;

/**
 * Every answer is written to local storage first, then sent to the server in the background. If the
 * network drops, the candidate keeps writing; the queue flushes when it comes back (FR-AP-EX-08).
 * Revisions only go up, and the server ignores an older revision, so a replay never overwrites newer work.
 */
export function loadLocal(attemptId: string): ResponseMap {
  try {
    return JSON.parse(localStorage.getItem(keyFor(attemptId)) ?? "{}") as ResponseMap;
  } catch {
    return {};
  }
}

export function saveLocal(attemptId: string, map: ResponseMap): void {
  try {
    localStorage.setItem(keyFor(attemptId), JSON.stringify(map));
  } catch { /* quota: server copy still holds */ }
}

export function clearLocal(attemptId: string): void {
  try { localStorage.removeItem(keyFor(attemptId)); } catch { /* ignore */ }
}

/** Merge what the server holds with what is on this machine: the higher revision wins per question. */
export function merge(local: ResponseMap, server: Array<{ paper_item_id: string; revision: number; answer: Answer; flagged: boolean }>): ResponseMap {
  const out: ResponseMap = { ...local };
  for (const s of server) {
    const l = out[s.paper_item_id];
    if (!l || l.revision <= s.revision) out[s.paper_item_id] = { answer: s.answer, flagged: s.flagged, revision: s.revision, time_spent_sec: l?.time_spent_sec ?? 0, dirty: false };
  }
  return out;
}

export function pending(map: ResponseMap) {
  return Object.entries(map).filter(([, r]) => r.dirty).map(([paper_item_id, r]) => ({ paper_item_id, revision: r.revision, answer: r.answer, flagged: r.flagged, time_spent_sec: Math.round(r.time_spent_sec) }));
}

export async function flush(attemptId: string, map: ResponseMap): Promise<{ sent: Array<{ paper_item_id: string; revision: number }>; view: StatusView } | null> {
  const batch = pending(map).slice(0, 100);
  if (!batch.length) return null;
  const view = await put<StatusView & { saved: string[]; stale: string[] }>(`/exam/attempts/${attemptId}/responses`, { responses: batch });
  return { sent: batch.map((b) => ({ paper_item_id: b.paper_item_id, revision: b.revision })), view };
}

export function isAnswered(a: Answer): boolean {
  if (!a) return false;
  return Object.values(a).some((v) => {
    if (v === null || v === undefined || v === "") return false;
    if (Array.isArray(v)) return v.some((x) => x !== "" && x !== null);
    if (typeof v === "object") return Object.keys(v).length > 0;
    if (typeof v === "string") return v.replace(/<[^>]*>/g, "").trim().length > 0;
    return true;
  });
}
