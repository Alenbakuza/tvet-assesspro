import { get, isApiError, post } from "@assess/api-client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Accommodation, Admission } from "../../lib/auth";
import { arrange, decryptPackage, downloadPackage, type Paper, type PaperItem, requestKey, type StatusView } from "../../lib/paper";
import { type Answer, clearLocal, flush, loadLocal, merge, pending, type ResponseMap, saveLocal } from "../../lib/responses";

export type Phase = "downloading" | "waiting" | "writing" | "submitting" | "done" | "error";
export type SaveState = "saved" | "saving" | "pending" | "offline";
export interface Receipt { receipt_ref: string; submitted_at: string; kind: string; items_total: number; items_answered: number; responses_digest: string; status: string }

interface StateOut extends StatusView {
  responses: Array<{ paper_item_id: string; revision: number; answer: Answer; flagged: boolean }>;
  item_order: string[] | null; option_orders: Record<string, string[]> | null; accommodations: Accommodation[];
}
interface Heartbeat extends StatusView { clock_skew_sec: number; autosave_seconds: number; offline_max_minutes: number; offline_authorised_until: string | null }

const KEY_POLL_MS = 5000;

/**
 * All writes for one attempt go through one queue. Heartbeat, autosave and the event log touch the
 * same attempt row, and the server rejects concurrent changes to it (412), so they run one at a time.
 */
let chain: Promise<unknown> = Promise.resolve();
function serial<T>(fn: () => Promise<T>): Promise<T> {
  const run = chain.then(fn, fn);
  chain = run.catch(() => undefined);
  return run;
}

/**
 * The attempt engine: download and verify the paper, wait for the key at the start time, decrypt,
 * then keep answers, the clock and the invigilator's controls in step with the server.
 * The server's clock is authoritative; the local countdown is only a display between heartbeats.
 */
export function useAttempt(adm: Admission) {
  const attemptId = adm.attempt_id;
  const [phase, setPhase] = useState<Phase>("downloading");
  const [error, setError] = useState<unknown>(null);
  const [paper, setPaper] = useState<Paper | null>(null);
  const [items, setItems] = useState<PaperItem[]>([]);
  const [view, setView] = useState<StatusView | null>(null);
  const [endsAtLocal, setEndsAtLocal] = useState<number | null>(null);
  const [responses, setResponses] = useState<ResponseMap>(() => loadLocal(attemptId));
  const [save, setSave] = useState<SaveState>("saved");
  const [lastSaved, setLastSaved] = useState<number | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [autosaveSec, setAutosaveSec] = useState(15);
  const [offlineUntil, setOfflineUntil] = useState<string | null>(null);
  const respRef = useRef(responses);
  respRef.current = responses;
  const events = useRef<Array<{ event: string; at: string; detail?: Record<string, unknown> }>>([]);
  const flushing = useRef(false);
  const phaseRef = useRef(phase);
  phaseRef.current = phase;

  const applyView = useCallback((v: StatusView) => {
    setView(v);
    setEndsAtLocal(v.remaining_sec !== null && v.remaining_sec !== undefined ? Date.now() + v.remaining_sec * 1000 : null);
    if (v.status === "submitted" || v.status === "marked") setPhase((p) => (p === "submitting" ? p : "done"));
  }, []);

  const logEvent = useCallback((event: string, detail?: Record<string, unknown>) => {
    events.current.push({ event, at: new Date().toISOString(), detail });
  }, []);

  // 1. Download the encrypted paper, then 2. wait for the key.
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    const start = async () => {
      try {
        const env = await downloadPackage(adm.session_id);
        if (cancelled) return;
        setPhase((p) => (p === "downloading" ? "waiting" : p));
        const poll = async () => {
          try {
            const k = await requestKey(attemptId);
            const p = await decryptPackage(env, k.key);
            const st = await get<StateOut>(`/exam/attempts/${attemptId}/state`);
            if (cancelled) return;
            setPaper(p);
            setItems(arrange(p, st.item_order ?? k.item_order, st.option_orders ?? k.option_orders));
            const merged = merge(loadLocal(attemptId), st.responses);
            setResponses(merged);
            saveLocal(attemptId, merged);
            applyView(st);
            setPhase(st.status === "submitted" || st.status === "marked" ? "done" : "writing");
          } catch (e) {
            if (cancelled) return;
            if (isApiError(e, "SESSION_NOT_STARTED") || isApiError(e, "NETWORK")) {
              timer = window.setTimeout(() => void poll(), KEY_POLL_MS);
            } else if (isApiError(e, "ATTEMPT_LOCKED") || isApiError(e, "SESSION_CLOSED")) {
              const st = await get<StatusView>(`/exam/attempts/${attemptId}/state`).catch(() => null);
              if (st) applyView(st);
              setError(e);
              setPhase("error");
            } else {
              setError(e);
              setPhase("error");
            }
          }
        };
        void poll();
      } catch (e) {
        if (!cancelled) { setError(e); setPhase("error"); }
      }
    };
    void start();
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [adm.session_id, attemptId, applyView, logEvent]);

  // Autosave: send dirty answers; keep them locally until the server confirms the revision.
  const doFlush = useCallback(async () => {
    if (flushing.current) return;
    if (!pending(respRef.current).length) { setSave("saved"); return; }
    flushing.current = true;
    setSave("saving");
    try {
      const r = await serial(() => flush(attemptId, respRef.current));
      if (r) {
        setResponses((cur) => {
          const next = { ...cur };
          for (const s of r.sent) {
            const c = next[s.paper_item_id];
            if (c && c.revision === s.revision) next[s.paper_item_id] = { ...c, dirty: false };
          }
          saveLocal(attemptId, next);
          return next;
        });
        applyView(r.view);
        setLastSaved(Date.now());
      }
      setSave(pending(respRef.current).length ? "pending" : "saved");
    } catch (e) {
      setSave(isApiError(e, "NETWORK") ? "offline" : "pending");
      if (isApiError(e, "ATTEMPT_LOCKED") || isApiError(e, "SESSION_CLOSED")) {
        const st = await get<StatusView>(`/exam/attempts/${attemptId}/state`).catch(() => null);
        if (st) applyView(st);
      }
    } finally {
      flushing.current = false;
    }
  }, [attemptId, applyView]);

  const setAnswer = useCallback((itemId: string, patch: { answer?: Answer; flagged?: boolean }) => {
    setResponses((cur) => {
      const c = cur[itemId] ?? { answer: null, flagged: false, revision: 0, time_spent_sec: 0, dirty: false };
      const next = { ...cur, [itemId]: { ...c, ...patch, revision: c.revision + 1, dirty: true } };
      saveLocal(attemptId, next);
      return next;
    });
    setSave((s) => (s === "offline" ? s : "pending"));
  }, [attemptId]);

  const addTime = useCallback((itemId: string, sec: number) => {
    if (sec <= 0) return;
    setResponses((cur) => {
      const c = cur[itemId];
      if (!c) return cur;
      const next = { ...cur, [itemId]: { ...c, time_spent_sec: c.time_spent_sec + sec } };
      saveLocal(attemptId, next);
      return next;
    });
  }, [attemptId]);

  // Debounced save after a change, and a steady interval as a backstop.
  useEffect(() => {
    if (phase !== "writing" || save !== "pending") return;
    const t = window.setTimeout(() => void doFlush(), 2500);
    return () => window.clearTimeout(t);
  }, [responses, phase, save, doFlush]);
  useEffect(() => {
    if (phase !== "writing") return;
    const t = window.setInterval(() => void doFlush(), autosaveSec * 1000);
    return () => window.clearInterval(t);
  }, [phase, autosaveSec, doFlush]);

  // Heartbeat: clock, pause/lock/extension from the invigilator, and the integrity event log.
  useEffect(() => {
    if (phase !== "writing" && phase !== "waiting") return;
    const beat = async () => {
      try {
        const hb = await serial(() => post<Heartbeat>(`/exam/attempts/${attemptId}/heartbeat`, { client_time: new Date().toISOString(), online: navigator.onLine, fullscreen: !!document.fullscreenElement }));
        if (phaseRef.current === "writing") applyView(hb);
        setAutosaveSec(Math.max(5, hb.autosave_seconds || 15));
        setOfflineUntil(hb.offline_authorised_until);
        if (events.current.length) {
          const batch = events.current.splice(0, 50);
          await serial(() => post(`/exam/attempts/${attemptId}/events`, { events: batch })).catch(() => { events.current.unshift(...batch); });
        }
        if (save === "offline") void doFlush();
      } catch (e) {
        if (isApiError(e, "NETWORK")) setSave("offline");
      }
    };
    void beat();
    const t = window.setInterval(() => void beat(), 10000);
    return () => window.clearInterval(t);
  }, [phase, attemptId, applyView, doFlush, save]);

  // Integrity signals: logged for the invigilator and the anomaly scorer, never acted on automatically.
  useEffect(() => {
    if (phase !== "writing") return;
    // Event names are the server's allow-list (CLIENT_EVENTS); anything else is ignored there.
    const vis = () => logEvent(document.hidden ? "visibility_hidden" : "visibility_visible");
    const blur = () => logEvent("focus_lost");
    const focus = () => logEvent("focus_returned");
    const fs = () => logEvent(document.fullscreenElement ? "fullscreen_enter" : "fullscreen_exit");
    const online = () => { logEvent("connection_restored"); void doFlush(); };
    const offline = () => { logEvent("connection_lost"); setSave("offline"); };
    const menu = (e: MouseEvent) => { e.preventDefault(); logEvent("context_menu"); };
    document.addEventListener("visibilitychange", vis);
    window.addEventListener("blur", blur);
    window.addEventListener("focus", focus);
    document.addEventListener("contextmenu", menu);
    document.addEventListener("fullscreenchange", fs);
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    const unload = (e: BeforeUnloadEvent) => { if (pending(respRef.current).length) e.preventDefault(); };
    window.addEventListener("beforeunload", unload);
    return () => {
      document.removeEventListener("visibilitychange", vis);
      window.removeEventListener("blur", blur);
      window.removeEventListener("focus", focus);
      document.removeEventListener("contextmenu", menu);
      document.removeEventListener("fullscreenchange", fs);
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
      window.removeEventListener("beforeunload", unload);
    };
  }, [phase, logEvent, doFlush]);

  const submit = useCallback(async () => {
    setPhase("submitting");
    try {
      const r = await serial(() => post<Receipt>(`/exam/attempts/${attemptId}/submit`, { confirm: true, responses: pending(respRef.current) }));
      setReceipt(r);
      clearLocal(attemptId);
      setPhase("done");
    } catch (e) {
      setError(e);
      setPhase("writing");
      throw e;
    }
  }, [attemptId]);

  const raiseHand = useCallback(async (lower: boolean) => {
    const v = await serial(() => post<StatusView>(`/exam/attempts/${attemptId}/hand`, { lower }));
    applyView(v);
  }, [attemptId, applyView]);

  return { phase, error, paper, items, view, endsAtLocal, responses, save, lastSaved, receipt, offlineUntil, setAnswer, addTime, submit, raiseHand, logEvent, flushNow: doFlush };
}
