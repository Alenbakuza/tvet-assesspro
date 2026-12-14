import { API_PREFIX, get } from "@assess/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { auth } from "../../lib/auth";

export interface Seat {
  candidate_id: string; seat_no: number | null; candidate_code: string; candidate_status: string; extra_minutes: number; student_no: string; name: string;
  workstation: string | null; attempt_id: string | null; status: string | null; started_at: string | null; ends_at: string | null; submitted_at: string | null;
  last_seen_at: string | null; hand_raised_at: string | null; locked_reason: string | null; individual_extra_min: number; interruptions: number;
  receipt_ref: string | null; answered: number; last_saved_at: string | null; accommodations: string[] | null; remaining_sec: number | null;
  seen_ago_sec: number | null; token_pending: boolean;
}
export interface Alert { id: string; kind: string; raised_at: string; detail: Record<string, unknown> | null; attempt_id: string | null; seat_no: number | null; name: string | null }
export interface Snapshot {
  session_id: string; status: string; server_time: string; started_at: string | null; standard_ends_at: string | null; paused_at: string | null;
  extension_min: number; total_items: number; counts: Record<string, number>; seats: Seat[]; alerts: Alert[];
}

/**
 * Live monitor feed (section 7.3). Reads the server-sent event stream with fetch so the bearer token
 * can be sent, and falls back to polling every five seconds if the stream drops or a proxy buffers it.
 */
export function useMonitor(sessionId: string): { snap: Snapshot | null; mode: "live" | "polling" | "connecting"; skewMs: number; refresh: () => void } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [mode, setMode] = useState<"live" | "polling" | "connecting">("connecting");
  const [skewMs, setSkew] = useState(0);
  const [tick, setTick] = useState(0);
  const qc = useQueryClient();

  useEffect(() => {
    const ctrl = new AbortController();
    let poll: ReturnType<typeof setInterval> | undefined;
    const accept = (s: Snapshot) => { setSnap(s); setSkew(Date.parse(s.server_time) - Date.now()); };
    const startPolling = () => {
      setMode("polling");
      const once = () => get<Snapshot>(`/sessions/${sessionId}/monitor`).then(accept).catch(() => undefined);
      void once();
      poll = setInterval(once, 5000);
    };
    (async () => {
      try {
        const res = await fetch(`${API_PREFIX}/sessions/${sessionId}/monitor/stream`, {
          headers: { Authorization: `Bearer ${auth.getState().token ?? ""}`, Accept: "text/event-stream" }, signal: ctrl.signal,
        });
        if (!res.ok || !res.body) throw new Error(String(res.status));
        setMode("live");
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += value;
          let idx: number;
          while ((idx = buf.indexOf("\n\n")) >= 0) {
            const chunk = buf.slice(0, idx);
            buf = buf.slice(idx + 2);
            const data = chunk.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("\n");
            if (data) accept(JSON.parse(data) as Snapshot);
          }
        }
        if (!ctrl.signal.aborted) startPolling();
      } catch {
        if (!ctrl.signal.aborted) startPolling();
      }
    })();
    return () => { ctrl.abort(); if (poll) clearInterval(poll); };
  }, [sessionId, tick]);

  const refresh = () => {
    void get<Snapshot>(`/sessions/${sessionId}/monitor`).then((s) => { setSnap(s); setSkew(Date.parse(s.server_time) - Date.now()); });
    void qc.invalidateQueries({ queryKey: ["sessions", sessionId] });
    if (mode === "polling") setTick((t) => t + 1);
  };
  return { snap, mode, skewMs, refresh };
}
