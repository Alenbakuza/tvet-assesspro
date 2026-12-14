import { get, post } from "@assess/api-client";
import { Alert as Banner, Badge, Button, Checkbox, Dialog, Field, Input, Select, Skeleton, Textarea, useToast } from "@assess/ui";
import { clock, cx, formatTime, human } from "@assess/utils";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowLeft, BellRing, CircleSlash, Clock3, Hand, KeyRound, Lock, LockOpen, Pause, Play, Plus, ScanLine, Send, ShieldAlert, Square, UserCheck, WifiOff, X,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { message } from "../../lib/errors";
import { Status } from "../../lib/ui";
import type { SessionDetail } from "../sessions/SessionPage";
import { useMonitor, type Seat, type Snapshot } from "./useMonitor";

type Tone = "writing" | "submitted" | "offline" | "locked" | "waiting" | "absent" | "hand" | "empty";
const TONE: Record<Tone, string> = {
  writing: "border-primary/30 bg-surface", submitted: "border-success/40 bg-success-soft", offline: "border-warning bg-warning-soft",
  locked: "border-danger bg-danger-soft", waiting: "border-dashed border-border-strong bg-surface-muted/60", absent: "border-border bg-surface-muted text-subtle",
  hand: "border-highlight bg-highlight-soft", empty: "border-dashed border-border bg-transparent",
};

function toneOf(s: Seat): Tone {
  if (s.hand_raised_at && s.status !== "submitted") return "hand";
  if (s.status === "locked") return "locked";
  if (s.status === "offline") return "offline";
  if (s.status === "submitted" || s.submitted_at) return "submitted";
  if (s.status === "in_progress") return "writing";
  if (s.candidate_status === "absent") return "absent";
  return "waiting";
}

/** I-02..I-06: the live room. Seat map, alerts, admitting candidates, session and attempt controls, incidents. */
export function MonitorPage() {
  const { id = "" } = useParams();
  const detail = useQuery({ queryKey: ["sessions", id], queryFn: () => get<SessionDetail>(`/sessions/${id}`) });
  const { snap, mode, skewMs, refresh } = useMonitor(id);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const [selected, setSelected] = useState<string | null>(null);
  const [dialog, setDialog] = useState<null | "control" | "extend" | "incident" | "admit">(null);
  const [control, setControl] = useState<string>("start");
  const [filter, setFilter] = useState<Tone | "all">("all");

  if (!detail.data || !snap) return <div className="flex flex-col gap-4"><Skeleton className="h-16" /><Skeleton className="h-[60vh]" /></div>;
  const s = detail.data;
  const serverNow = now + skewMs;
  const remaining = snap.standard_ends_at ? Math.max(0, Math.round((Date.parse(snap.standard_ends_at) - serverNow) / 1000)) + (snap.status === "paused" ? 0 : 0) : null;
  const seatsByNo = new Map(snap.seats.filter((x) => x.seat_no).map((x) => [x.seat_no!, x]));
  const unseated = snap.seats.filter((x) => !x.seat_no);
  const cols = Math.max(4, s.layout_cols || 6);
  const slots = Math.max(s.capacity, ...snap.seats.map((x) => x.seat_no ?? 0));
  const sel = snap.seats.find((x) => x.candidate_id === selected) ?? null;
  const counts = snap.seats.reduce<Record<Tone, number>>((acc, x) => { acc[toneOf(x)] = (acc[toneOf(x)] ?? 0) + 1; return acc; }, {} as Record<Tone, number>);
  const nextActions = ["open", "start", "pause", "resume", "close"].filter((a) => s.allowed_actions.includes(a));

  return (
    <div className="-mx-4 -mt-4 flex min-h-[calc(100vh-4rem)] flex-col sm:-mx-6 lg:-mx-8">
      {/* Session bar: the clock and the controls everyone in the room needs. */}
      <div className="sticky top-0 z-20 border-b border-border bg-surface/95 px-4 py-3 backdrop-blur sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link to="/invigilate" aria-label="Back to my sessions" className="grid size-9 place-items-center rounded-lg hover:bg-surface-muted"><ArrowLeft className="size-5" /></Link>
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-subtle">
              {s.subject_code} · {s.venue_name}
              <span className={cx("inline-flex items-center gap-1 normal-case tracking-normal", mode === "live" ? "text-success" : "text-warning")}>
                <span className={cx("size-1.5 rounded-full", mode === "live" ? "animate-pulse bg-success" : "bg-warning")} aria-hidden />{mode === "live" ? "Live" : mode === "polling" ? "Updating every 5 s" : "Connecting"}
              </span>
            </p>
            <p className="truncate font-semibold">{s.assessment_name}</p>
          </div>
          <div className="flex items-baseline gap-2" aria-live="off">
            <Clock3 aria-hidden className="size-5 self-center text-muted" />
            <span className={cx("font-mono text-3xl font-semibold tabular-nums", remaining !== null && remaining < 600 && snap.status === "started" && "text-danger")}>
              {snap.status === "started" || snap.status === "paused" ? clock(remaining ?? 0) : formatTime(s.starts_at)}
            </span>
            <span className="text-sm text-muted">{snap.status === "paused" ? "paused" : snap.status === "started" ? "left" : snap.status === "closed" ? "closed" : "start"}{snap.extension_min ? ` · +${snap.extension_min} min` : ""}</span>
          </div>
          <Status value={snap.status} />
          <div className="ml-auto flex flex-wrap gap-2">
            {s.can.attend && <Button variant="secondary" size="sm" icon={<ScanLine aria-hidden className="size-4" />} onClick={() => setDialog("admit")}>Admit</Button>}
            {s.can.incident && <Button variant="secondary" size="sm" icon={<ShieldAlert aria-hidden className="size-4" />} onClick={() => setDialog("incident")}>Incident</Button>}
            {s.can.control && ["started", "paused"].includes(snap.status) && <Button variant="secondary" size="sm" icon={<Plus aria-hidden className="size-4" />} onClick={() => setDialog("extend")}>Extend</Button>}
            {s.can.control && nextActions.map((a) => (
              <Button key={a} size="sm" variant={a === "close" ? "danger" : "primary"} icon={a === "pause" ? <Pause aria-hidden className="size-4" /> : a === "close" ? <Square aria-hidden className="size-4" /> : <Play aria-hidden className="size-4" />}
                onClick={() => { setControl(a); setDialog("control"); }}>{a === "open" ? "Open doors" : a === "start" ? "Start exam" : human(a)}</Button>
            ))}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5" role="toolbar" aria-label="Filter seats">
          {([["all", "All", snap.seats.length], ["writing", "Writing", counts.writing], ["waiting", "Not started", counts.waiting], ["hand", "Hand up", counts.hand], ["offline", "Offline", counts.offline], ["locked", "Locked", counts.locked], ["submitted", "Submitted", counts.submitted], ["absent", "Absent", counts.absent]] as Array<[Tone | "all", string, number | undefined]>).map(([k, l, n]) => (
            <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}
              className={cx("inline-flex min-h-8 items-center gap-1.5 rounded-full px-3 text-sm ring-1 transition", filter === k ? "bg-text text-canvas ring-text" : "ring-border hover:ring-border-strong")}>
              {k !== "all" && <span className={cx("size-2 rounded-full", { writing: "bg-primary", waiting: "bg-border-strong", hand: "bg-highlight", offline: "bg-warning", locked: "bg-danger", submitted: "bg-success", absent: "bg-subtle", empty: "" }[k])} aria-hidden />}
              {l}<span className="tabular-nums opacity-70">{n ?? 0}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid flex-1 gap-0 lg:grid-cols-[minmax(0,1fr)_360px]">
        <main className="p-4 sm:p-6 lg:p-8">
          {snap.status === "paused" && <div className="mb-4"><Banner tone="warning" title="The session is paused">Candidates' clocks are stopped. Resume when the room is ready.</Banner></div>}
          <p className="mb-3 text-center text-xs font-semibold uppercase tracking-[0.2em] text-subtle">Front of the room</p>
          <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }} role="grid" aria-label="Seat map">
            {Array.from({ length: slots }, (_, i) => i + 1).map((n) => {
              const seat = seatsByNo.get(n);
              if (!seat) return <div key={n} className={cx("grid min-h-24 place-items-center rounded-xl border text-xs text-subtle", TONE.empty)} role="gridcell" aria-label={`Seat ${n}, empty`}>{n}</div>;
              const tone = toneOf(seat);
              const dim = filter !== "all" && filter !== tone;
              return (
                <button key={n} role="gridcell" onClick={() => setSelected(seat.candidate_id)} aria-label={`Seat ${n}, ${seat.name}, ${human(tone)}`}
                  className={cx("relative flex min-h-24 flex-col items-start gap-0.5 rounded-xl border-2 p-2 text-left transition hover:shadow-[var(--shadow-raised)] focus-visible:outline-2",
                    TONE[tone], dim && "opacity-25", selected === seat.candidate_id && "ring-2 ring-primary ring-offset-2 ring-offset-canvas")}>
                  <span className="flex w-full items-center justify-between text-xs font-semibold text-muted"><span className="tabular-nums">{n}</span>
                    {tone === "hand" && <Hand aria-hidden className="size-4 animate-bounce text-highlight" />}
                    {tone === "offline" && <WifiOff aria-hidden className="size-4 text-warning" />}
                    {tone === "locked" && <Lock aria-hidden className="size-4 text-danger" />}
                    {tone === "submitted" && <Send aria-hidden className="size-3.5 text-success" />}
                  </span>
                  <span className="line-clamp-1 text-[13px] font-semibold leading-tight">{seat.name}</span>
                  {seat.attempt_id && tone !== "submitted" ? (
                    <>
                      <span className="mt-auto h-1 w-full overflow-hidden rounded-full bg-surface-muted"><span className="block h-full rounded-full bg-primary" style={{ width: `${(seat.answered / Math.max(1, snap.total_items)) * 100}%` }} /></span>
                      <span className="flex w-full justify-between text-[11px] tabular-nums text-muted"><span>{seat.answered}/{snap.total_items}</span>{seat.remaining_sec !== null && <span>{clock(Math.max(0, seat.remaining_sec - Math.round((now - Date.parse(snap.server_time) + skewMs) / 1000)))}</span>}</span>
                    </>
                  ) : <span className="mt-auto text-[11px] text-muted">{tone === "submitted" ? `Submitted ${seat.submitted_at ? formatTime(seat.submitted_at) : ""}` : seat.token_pending ? "Token issued" : human(seat.candidate_status)}</span>}
                  {(seat.accommodations?.length || seat.extra_minutes > 0) && <span className="absolute -right-1 -top-1 grid size-4 place-items-center rounded-full bg-info text-[9px] font-bold text-white" title={seat.accommodations?.join(", ")} aria-label="Has accommodations">A</span>}
                </button>
              );
            })}
          </div>
          {unseated.length > 0 && (
            <div className="mt-6">
              <p className="mb-2 text-sm font-semibold">No seat allocated</p>
              <div className="flex flex-wrap gap-2">{unseated.map((u) => <button key={u.candidate_id} onClick={() => setSelected(u.candidate_id)} className="rounded-lg border border-dashed border-border-strong px-3 py-2 text-sm hover:bg-surface-muted">{u.name}</button>)}</div>
            </div>
          )}
        </main>

        <aside className="border-t border-border bg-surface lg:border-l lg:border-t-0">
          <div className="lg:sticky lg:top-[132px] lg:max-h-[calc(100vh-140px)] lg:overflow-y-auto">
            {sel ? <SeatPanel seat={sel} snap={snap} sessionId={s.id} canControl={!!s.can.control} onClose={() => setSelected(null)} onChanged={refresh} />
              : <AlertsPanel snap={snap} onPick={(attempt) => setSelected(snap.seats.find((x) => x.attempt_id === attempt)?.candidate_id ?? null)} onChanged={refresh} sessionId={s.id} />}
          </div>
        </aside>
      </div>

      {dialog === "control" && <ControlDialog sessionId={s.id} action={control} snap={snap} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refresh(); }} />}
      {dialog === "extend" && <ExtendDialog sessionId={s.id} seats={snap.seats} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refresh(); }} />}
      {dialog === "incident" && <IncidentDialog sessionId={s.id} seats={snap.seats} preselect={sel?.candidate_id} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refresh(); }} />}
      {dialog === "admit" && <AdmitDialog sessionId={s.id} onClose={() => setDialog(null)} onDone={(cid) => { setDialog(null); refresh(); setSelected(cid); }} />}
    </div>
  );
}

const ALERT_LABEL: Record<string, string> = {
  disconnected: "Lost connection", hand_raised: "Hand raised", focus_lost: "Left the exam window", fullscreen_exit: "Left full screen",
  multiple_logins: "Signed in twice", clock_skew: "Workstation clock is wrong", time_low: "Ten minutes left",
};

function AlertsPanel({ snap, sessionId, onPick, onChanged }: { snap: Snapshot; sessionId: string; onPick: (attemptId: string) => void; onChanged: () => void }) {
  const ack = useMutation({ mutationFn: (id: string) => post(`/alerts/${id}/acknowledge`), onSuccess: onChanged });
  const incidents = useQuery({ queryKey: ["sessions", sessionId, "incidents"], queryFn: () => get<Array<{ id: string; category: string; description: string; created_at: string; recorded_by: string; seat_no: number | null; candidate: string | null }>>(`/sessions/${sessionId}/incidents`), refetchInterval: 30_000 });
  return (
    <div className="flex flex-col gap-5 p-4 sm:p-5">
      <section aria-labelledby="alerts-h">
        <h2 id="alerts-h" className="mb-3 flex items-center gap-2 font-semibold"><BellRing aria-hidden className="size-4" />Alerts<Badge tone={snap.alerts.length ? "danger" : "neutral"}>{snap.alerts.length}</Badge></h2>
        {snap.alerts.length === 0 ? <p className="text-sm text-muted">All quiet. Alerts appear here when a candidate disconnects, leaves the exam window or raises a hand.</p> : (
          <ul className="flex flex-col gap-2" aria-live="polite">
            {snap.alerts.map((a) => (
              <li key={a.id} className={cx("flex items-start gap-3 rounded-lg border p-3", a.kind === "hand_raised" ? "border-highlight/50 bg-highlight-soft" : "border-warning/50 bg-warning-soft/60")}>
                {a.kind === "hand_raised" ? <Hand aria-hidden className="mt-0.5 size-4 text-highlight" /> : <WifiOff aria-hidden className="mt-0.5 size-4 text-warning" />}
                <button className="min-w-0 flex-1 text-left" onClick={() => a.attempt_id && onPick(a.attempt_id)}>
                  <span className="block text-sm font-semibold">{ALERT_LABEL[a.kind] ?? human(a.kind)}</span>
                  <span className="block text-sm text-muted">Seat {a.seat_no ?? "?"} · {a.name} · {formatTime(a.raised_at)}</span>
                </button>
                <Button size="sm" variant="ghost" aria-label="Acknowledge" loading={ack.isPending && ack.variables === a.id} onClick={() => ack.mutate(a.id)}>OK</Button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="inc-h">
        <h2 id="inc-h" className="mb-3 flex items-center gap-2 font-semibold"><ShieldAlert aria-hidden className="size-4" />Incidents</h2>
        {!incidents.data?.length ? <p className="text-sm text-muted">None recorded.</p> : (
          <ul className="flex flex-col gap-2">
            {incidents.data.map((i) => (
              <li key={i.id} className="rounded-lg border border-border p-3 text-sm">
                <p className="flex items-center gap-2"><Badge tone={i.category === "misconduct" ? "danger" : "warning"}>{human(i.category)}</Badge><span className="text-xs text-subtle">{formatTime(i.created_at)} · {i.recorded_by}</span></p>
                {i.candidate && <p className="mt-1 font-medium">Seat {i.seat_no} · {i.candidate}</p>}
                <p className="mt-1 text-muted">{i.description}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
      <p className="text-xs text-subtle">Select a seat to admit the candidate, issue a new token, lock, unlock, extend or submit on their behalf. Every action is logged with your name.</p>
    </div>
  );
}

function SeatPanel({ seat, snap, sessionId, canControl, onClose, onChanged }: { seat: Seat; snap: Snapshot; sessionId: string; canControl: boolean; onClose: () => void; onChanged: () => void }) {
  const toast = useToast();
  const [token, setToken] = useState<{ token: string; expires_at: string } | null>(null);
  const [act, setAct] = useState<null | "lock" | "unlock" | "submit" | "offline" | "token" | "extend">(null);
  const [reason, setReason] = useState("");
  const [mins, setMins] = useState("10");
  const admit = useMutation({
    mutationFn: () => post<{ token: string; expires_at: string }>(`/sessions/${sessionId}/candidates/${seat.candidate_id}/present`, { method: "manual", identity_checked: true }),
    onSuccess: (r) => { setToken(r); onChanged(); },
  });
  const absent = useMutation({ mutationFn: () => post(`/sessions/${sessionId}/candidates/${seat.candidate_id}/absent`), onSuccess: () => { toast("Marked absent"); onChanged(); } });
  const run = useMutation({
    mutationFn: () => act === "token"
      ? post<{ token: string; expires_at: string }>(`/sessions/${sessionId}/candidates/${seat.candidate_id}/token`, { reason })
      : act === "extend" ? post(`/sessions/${sessionId}/extend`, { minutes: Number(mins), reason, attempt_ids: [seat.attempt_id] })
      : post(`/sessions/${sessionId}/attempts/${seat.attempt_id}/${act}`, { reason: reason || null }),
    onSuccess: (r) => {
      if (act === "token") setToken(r as { token: string; expires_at: string });
      toast(act === "token" ? "New token issued" : act === "extend" ? `Added ${mins} minutes` : `Attempt ${act === "offline" ? "marked offline" : `${act}ed`}`.replace("submited", "submitted"));
      setAct(null); setReason(""); onChanged();
    },
  });
  const tone = toneOf(seat);
  const present = ["present"].includes(seat.candidate_status);
  const needsReason = act !== null && act !== "unlock";

  return (
    <div className="flex flex-col gap-4 p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-surface-muted text-lg font-semibold tabular-nums">{seat.seat_no ?? "—"}</span>
        <div className="min-w-0 flex-1">
          <p className="text-lg font-semibold leading-tight">{seat.name}</p>
          <p className="text-sm text-muted">{seat.student_no} · code <span className="font-mono">{seat.candidate_code}</span></p>
        </div>
        <Button size="sm" variant="ghost" aria-label="Close" onClick={onClose}><X className="size-4" /></Button>
      </div>
      <div className="flex flex-wrap gap-1.5"><Status value={seat.status ?? seat.candidate_status} />{seat.accommodations?.map((a) => <Badge key={a} tone="info">{a}</Badge>)}</div>

      {token && (
        <div className="rounded-xl border-2 border-primary bg-primary-soft p-4 text-center">
          <p className="text-sm text-muted">Read this token to the candidate</p>
          <p className="my-1 font-mono text-4xl font-bold tracking-[0.15em]">{token.token}</p>
          <p className="text-xs text-muted">Valid until {formatTime(token.expires_at)}. They type it into the exam client.</p>
        </div>
      )}

      <dl className="grid grid-cols-2 gap-3 rounded-lg bg-surface-muted/60 p-3 text-sm">
        <div><dt className="text-xs text-subtle">Answered</dt><dd className="font-semibold tabular-nums">{seat.answered} of {snap.total_items}</dd></div>
        <div><dt className="text-xs text-subtle">Time left</dt><dd className="font-semibold tabular-nums">{seat.remaining_sec !== null ? clock(seat.remaining_sec) : "—"}</dd></div>
        <div><dt className="text-xs text-subtle">Last seen</dt><dd className={cx("font-semibold", (seat.seen_ago_sec ?? 0) > 120 && "text-warning")}>{seat.seen_ago_sec !== null ? `${seat.seen_ago_sec < 60 ? `${seat.seen_ago_sec} s` : `${Math.round(seat.seen_ago_sec / 60)} min`} ago` : "—"}</dd></div>
        <div><dt className="text-xs text-subtle">Last saved</dt><dd className="font-semibold">{seat.last_saved_at ? formatTime(seat.last_saved_at) : "—"}</dd></div>
        <div><dt className="text-xs text-subtle">Interruptions</dt><dd className="font-semibold tabular-nums">{seat.interruptions}</dd></div>
        <div><dt className="text-xs text-subtle">Extra time</dt><dd className="font-semibold tabular-nums">{seat.extra_minutes + seat.individual_extra_min} min</dd></div>
        {seat.receipt_ref && <div className="col-span-2"><dt className="text-xs text-subtle">Receipt</dt><dd className="font-mono">{seat.receipt_ref}</dd></div>}
        {seat.locked_reason && <div className="col-span-2"><dt className="text-xs text-subtle">Locked because</dt><dd>{seat.locked_reason}</dd></div>}
      </dl>
      {(admit.isError || absent.isError) && <Banner tone="danger">{message(admit.error ?? absent.error)}</Banner>}

      <div className="flex flex-col gap-2">
        {!present && seat.candidate_status !== "absent" && <Button icon={<UserCheck aria-hidden className="size-4" />} loading={admit.isPending} onClick={() => admit.mutate()}>ID checked: admit and issue token</Button>}
        {!present && seat.candidate_status !== "absent" && <Button variant="secondary" icon={<CircleSlash aria-hidden className="size-4" />} loading={absent.isPending} onClick={() => absent.mutate()}>Mark absent</Button>}
        {present && tone !== "submitted" && <Action icon={<KeyRound className="size-4" />} onClick={() => setAct("token")}>Issue a new token</Action>}
        {seat.attempt_id && tone !== "submitted" && <>
          {tone === "locked" ? <Action icon={<LockOpen className="size-4" />} onClick={() => setAct("unlock")}>Unlock</Action> : <Action icon={<Lock className="size-4" />} onClick={() => setAct("lock")}>Lock the attempt</Action>}
          {canControl && <Action icon={<Plus className="size-4" />} onClick={() => setAct("extend")}>Give extra time</Action>}
          {tone !== "offline" && <Action icon={<WifiOff className="size-4" />} onClick={() => setAct("offline")}>Move to paper (offline)</Action>}
          <Action danger icon={<Send className="size-4" />} onClick={() => setAct("submit")}>Submit on their behalf</Action>
        </>}
      </div>

      <Dialog open={!!act} onOpenChange={(o) => !o && setAct(null)}
        title={{ lock: "Lock this attempt", unlock: "Unlock this attempt", submit: "Submit on the candidate's behalf", offline: "Move to a paper script", token: "Issue a new token", extend: "Give extra time" }[act ?? "lock"]}
        description={{ lock: "The candidate's screen locks and their clock keeps running.", unlock: "The candidate continues where they stopped.", submit: "Their saved answers are submitted now. This cannot be undone.", offline: "Use when a workstation fails and the candidate continues on paper.", token: "The old token stops working.", extend: "Only this candidate gets the extra minutes." }[act ?? "lock"]}
        footer={<><Button variant="secondary" onClick={() => setAct(null)}>Cancel</Button><Button variant={act === "submit" ? "danger" : "primary"} loading={run.isPending} disabled={needsReason && reason.trim().length < 3} onClick={() => run.mutate()}>Confirm</Button></>}>
        {run.isError && <div className="mb-3"><Banner tone="danger">{message(run.error)}</Banner></div>}
        <div className="flex flex-col gap-3">
          {act === "extend" && <Field label="Minutes">{(f) => <Input {...f} inputMode="numeric" value={mins} onChange={(e) => setMins(e.target.value.replace(/\D/g, ""))} />}</Field>}
          <Field label="Reason for the log" required={needsReason}>{(f) => <Textarea {...f} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
        </div>
      </Dialog>
    </div>
  );
}

function Action({ children, icon, onClick, danger }: { children: ReactNode; icon: ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button onClick={onClick} className={cx("flex min-h-11 items-center gap-3 rounded-lg border px-3 text-left text-sm font-medium transition", danger ? "border-danger/30 text-danger hover:bg-danger-soft" : "border-border hover:bg-surface-muted")}>
      <span aria-hidden>{icon}</span>{children}
    </button>
  );
}

function ControlDialog({ sessionId, action, snap, onClose, onDone }: { sessionId: string; action: string; snap: Snapshot; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  const m = useMutation({ mutationFn: () => post(`/sessions/${sessionId}/${action}`, { reason: reason || null }), onSuccess: () => { toast(`Session ${action === "open" ? "opened" : action === "close" ? "closed" : `${action}ed`}`.replace("pauseed", "paused").replace("resumeed", "resumed")); onDone(); } });
  const writing = snap.seats.filter((x) => ["in_progress", "offline", "locked"].includes(x.status ?? "")).length;
  const text: Record<string, string> = {
    open: "Candidates can sign in with their tokens and wait on the instructions screen.",
    start: "The paper key is released and every admitted candidate's clock starts now.",
    pause: "Every candidate's screen and clock stop until you resume. Use for fire alarms or power failures.",
    resume: "Clocks continue from where they stopped.",
    close: writing ? `${writing} candidate(s) are still writing. Their saved answers will be submitted.` : "All attempts are closed and the session is finished.",
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={action === "open" ? "Open the doors" : action === "start" ? "Start the exam" : `${human(action)} the session`} description={text[action]}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={action === "close" ? "danger" : "primary"} loading={m.isPending} disabled={action === "pause" && reason.trim().length < 3} onClick={() => m.mutate()}>{human(action)}</Button></>}>
      {m.isError && <div className="mb-3"><Banner tone="danger">{message(m.error)}</Banner></div>}
      <Field label="Note for the session log" required={action === "pause"}>{(f) => <Input {...f} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
    </Dialog>
  );
}

function ExtendDialog({ sessionId, seats, onClose, onDone }: { sessionId: string; seats: Seat[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [mins, setMins] = useState("10");
  const [reason, setReason] = useState("");
  const [who, setWho] = useState<string[]>([]);
  const writing = seats.filter((x) => x.attempt_id && !["submitted"].includes(x.status ?? ""));
  const m = useMutation({ mutationFn: () => post(`/sessions/${sessionId}/extend`, { minutes: Number(mins), reason, attempt_ids: who }), onSuccess: () => { toast(`Added ${mins} minutes`); onDone(); } });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Extend time" description="Leave everyone unticked to extend the whole session. Extensions beyond the policy limit need the exam officer."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!Number(mins) || reason.trim().length < 3} onClick={() => m.mutate()}>Extend</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Banner tone="danger">{message(m.error)}</Banner>}
        <Field label="Minutes">{(f) => <Input {...f} inputMode="numeric" value={mins} onChange={(e) => setMins(e.target.value.replace(/\D/g, ""))} />}</Field>
        <Field label="Reason" required>{(f) => <Input {...f} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Power dip in the lab at 10:20" />}</Field>
        <fieldset className="max-h-48 overflow-y-auto"><legend className="mb-1 text-sm font-medium">Only these candidates</legend>
          {writing.map((x) => <Checkbox key={x.attempt_id!} label={`Seat ${x.seat_no} · ${x.name}`} checked={who.includes(x.attempt_id!)} onChange={() => setWho(who.includes(x.attempt_id!) ? who.filter((y) => y !== x.attempt_id) : [...who, x.attempt_id!])} />)}
        </fieldset>
      </div>
    </Dialog>
  );
}

function IncidentDialog({ sessionId, seats, preselect, onClose, onDone }: { sessionId: string; seats: Seat[]; preselect?: string; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [f, setF] = useState({ category: "technical", description: "", candidate: preselect ?? "", lock: false });
  const m = useMutation({
    mutationFn: () => post(`/sessions/${sessionId}/incidents`, { category: f.category, description: f.description, session_candidate_id: f.candidate || null, lock_attempt: f.lock, evidence_file_ids: [] }),
    onSuccess: () => { toast("Incident recorded"); onDone(); },
  });
  const sorted = useMemo(() => [...seats].sort((a, b) => (a.seat_no ?? 999) - (b.seat_no ?? 999)), [seats]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Record an incident" description="Misconduct incidents are passed to the integrity officer."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={f.description.trim().length < 5} onClick={() => m.mutate()}>Record</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Banner tone="danger">{message(m.error)}</Banner>}
        <Field label="Kind">{(p) => <Select {...p} value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{["technical", "disturbance", "medical", "misconduct", "other"].map((c) => <option key={c} value={c}>{human(c)}</option>)}</Select>}</Field>
        <Field label="Candidate">{(p) => <Select {...p} value={f.candidate} onChange={(e) => setF({ ...f, candidate: e.target.value })}><option value="">The whole room</option>{sorted.map((x) => <option key={x.candidate_id} value={x.candidate_id}>Seat {x.seat_no ?? "—"} · {x.name}</option>)}</Select>}</Field>
        <Field label="What happened" required>{(p) => <Textarea {...p} rows={4} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
        {f.candidate && <Checkbox label="Lock the candidate's attempt now" checked={f.lock} onChange={(e) => setF({ ...f, lock: e.target.checked })} />}
      </div>
    </Dialog>
  );
}

function AdmitDialog({ sessionId, onClose, onDone }: { sessionId: string; onClose: () => void; onDone: (candidateId: string) => void }) {
  const [code, setCode] = useState("");
  const [found, setFound] = useState<{ id: string; name: string; seat_no: number | null; status: string; student_no: string } | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [checked, setChecked] = useState(false);
  const scan = useMutation({ mutationFn: () => post<{ id: string; name: string; seat_no: number | null; status: string; student_no: string }>(`/sessions/${sessionId}/scan`, { code }), onSuccess: (r) => { setFound(r); setToken(null); setChecked(false); } });
  const admit = useMutation({ mutationFn: () => post<{ token: string }>(`/sessions/${sessionId}/candidates/${found!.id}/present`, { method: code.startsWith("AP:") ? "qr" : "search", identity_checked: true }), onSuccess: (r) => setToken(r.token) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Admit a candidate" description="Scan the admission letter's QR code, or type the candidate code or student number."
      footer={token ? <Button onClick={() => onDone(found!.id)}>Done</Button> : <Button variant="secondary" onClick={onClose}>Close</Button>}>
      <div className="flex flex-col gap-4">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (code.trim()) scan.mutate(); }}>
          <Input autoFocus aria-label="Code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="Scan or type a code" className="font-mono" />
          <Button type="submit" loading={scan.isPending} icon={<ScanLine aria-hidden className="size-4" />}>Find</Button>
        </form>
        {scan.isError && <Banner tone="danger">{message(scan.error)}</Banner>}
        {found && !token && (
          <div className="rounded-xl border border-border p-4">
            <p className="text-lg font-semibold">{found.name}</p>
            <p className="text-sm text-muted">{found.student_no} · seat {found.seat_no ?? "not allocated"} · {human(found.status)}</p>
            <div className="mt-3"><Checkbox label="I have checked their student card or ID" checked={checked} onChange={(e) => setChecked(e.target.checked)} /></div>
            {admit.isError && <div className="mt-3"><Banner tone="danger">{message(admit.error)}</Banner></div>}
            <Button className="mt-3 w-full" disabled={!checked} loading={admit.isPending} onClick={() => admit.mutate()}>Admit and issue token</Button>
          </div>
        )}
        {token && (
          <div className="rounded-xl border-2 border-primary bg-primary-soft p-5 text-center">
            <p className="text-sm text-muted">Seat {found?.seat_no} · read this token to {found?.name.split(" ")[0]}</p>
            <p className="my-2 font-mono text-4xl font-bold tracking-[0.15em]">{token}</p>
          </div>
        )}
      </div>
    </Dialog>
  );
}
