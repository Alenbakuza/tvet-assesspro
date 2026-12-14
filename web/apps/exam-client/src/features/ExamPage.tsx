import { AnswerInput, Alert, Button, Card, Dialog, Html } from "@assess/ui";
import { cx, formatDateTime } from "@assess/utils";
import {
  AArrowDown, AArrowUp, Calculator as CalcIcon, CheckCircle2, ChevronLeft, ChevronRight, CircleDashed, Clock, Cloud, CloudOff, Contrast, Download,
  Flag, Hand, Loader2, Lock, Maximize, PauseCircle, Printer, ShieldCheck, TriangleAlert,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Navigate } from "react-router";
import { type Admission, examAuth } from "../lib/auth";
import { message } from "../lib/errors";
import type { PaperItem } from "../lib/paper";
import { isAnswered } from "../lib/responses";
import { Calculator } from "./exam/Calculator";
import { type Receipt, useAttempt } from "./exam/useAttempt";
import { Frame } from "./Frame";

export function ExamPage() {
  const adm = examAuth((s) => s.admission);
  if (!adm) return <Navigate to="/" replace />;
  return <Attempt adm={adm} />;
}

function useNow(ms = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), ms); return () => window.clearInterval(t); }, [ms]);
  return now;
}

const fmt = (sec: number) => {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}` : `${m}:${String(r).padStart(2, "0")}`;
};

/** Applies the candidate's display accommodations (font size, contrast) and lets them adjust. */
function useDisplay(adm: Admission) {
  const acc = adm.accommodations ?? [];
  const startScale = Math.max(1, ...acc.map((a) => Number(a.font_scale ?? 1) || 1));
  const [scale, setScale] = useState(startScale);
  const [contrast, setContrast] = useState(acc.some((a) => a.high_contrast));
  useEffect(() => { document.documentElement.style.setProperty("--exam-scale", String(scale)); }, [scale]);
  useEffect(() => {
    if (contrast) document.documentElement.dataset.contrast = "high"; else delete document.documentElement.dataset.contrast;
    return () => { delete document.documentElement.dataset.contrast; };
  }, [contrast]);
  return { scale, setScale, contrast, setContrast, extraTime: acc.find((a) => a.extra_time_pct)?.extra_time_pct ?? null };
}

function Attempt({ adm }: { adm: Admission }) {
  const a = useAttempt(adm);
  const display = useDisplay(adm);
  if (a.phase === "downloading" || a.phase === "waiting") return <Waiting adm={a.phase === "waiting" ? adm : adm} ready={a.phase === "waiting"} extra={display.extraTime} />;
  if (a.phase === "error") return <Blocked adm={adm} error={a.error} locked={a.view?.locked_reason ?? null} />;
  if (a.phase === "done") return <Done adm={adm} receipt={a.receipt} submittedAt={a.view?.submitted_at ?? null} receiptRef={a.view?.receipt_ref ?? null} />;
  return <Writing adm={adm} a={a} display={display} />;
}

/* ───────────────────────── Waiting room ───────────────────────── */

function Waiting({ adm, ready, extra }: { adm: Admission; ready: boolean; extra: number | null }) {
  const now = useNow();
  return (
    <Frame wide aside={<span className="tabular-nums">{new Date(now).toLocaleTimeString("en-ZA")}</span>}>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wider text-primary">{adm.assessment.subject_code} · {adm.assessment.venue}</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">{adm.assessment.name}</h1>
          <p className="mt-1 text-lg text-muted">{adm.assessment.subject_name}</p>
          <Card className="mt-8 p-6">
            <div className="flex items-center gap-4">
              {ready ? <span className="grid size-12 place-items-center rounded-full bg-success-soft text-success"><ShieldCheck aria-hidden className="size-6" /></span>
                : <span className="grid size-12 place-items-center rounded-full bg-surface-muted text-muted"><Download aria-hidden className="size-6" /></span>}
              <div>
                <p className="font-semibold">{ready ? "Your paper is on this computer and locked" : "Downloading your paper…"}</p>
                <p className="text-sm text-muted">{ready ? "It opens automatically when the invigilator starts the exam. Do not close this window." : "This takes a few seconds. The paper is encrypted and checked."}</p>
              </div>
              {ready && <Loader2 aria-label="Waiting for the start" className="ml-auto size-5 animate-spin text-subtle" />}
            </div>
          </Card>
          <h2 className="mt-8 font-semibold">Before you start</h2>
          <ul className="mt-3 flex list-disc flex-col gap-2 pl-5 text-muted">
            <li>Your answers save automatically. If the network drops, keep writing: they are kept on this computer and sent when it reconnects.</li>
            <li>Stay in this window. Leaving it is recorded for the invigilator.</li>
            <li>Raise your hand on screen or in the room if you need help.</li>
            <li>Only the tools shown at the top of the exam are allowed.</li>
          </ul>
        </div>
        <Card className="h-fit p-6">
          <p className="text-xs font-semibold uppercase tracking-wider text-subtle">Candidate</p>
          <p className="mt-1 text-xl font-semibold">{adm.candidate.name}</p>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-subtle">Student number</dt><dd className="font-medium tabular-nums">{adm.candidate.student_no}</dd></div>
            <div><dt className="text-subtle">Seat</dt><dd className="font-medium">{adm.candidate.seat_no ?? "—"}</dd></div>
            <div className="col-span-2"><dt className="text-subtle">Candidate code</dt><dd className="font-mono font-medium">{adm.candidate.code}</dd></div>
          </dl>
          {adm.accommodations.length > 0 && (
            <div className="mt-4 rounded-lg bg-info-soft p-3 text-sm">
              <p className="font-medium text-info">Your support is applied</p>
              <ul className="mt-1 text-muted">{adm.accommodations.map((x) => <li key={x.label}>{x.label}</li>)}</ul>
              {extra && <p className="mt-1 text-muted">Your clock includes {extra}% extra time.</p>}
            </div>
          )}
          <p className="mt-4 text-sm text-subtle">Not you? Tell the invigilator now.</p>
        </Card>
      </div>
    </Frame>
  );
}

/* ───────────────────────── Writing ───────────────────────── */

type Engine = ReturnType<typeof useAttempt>;
type Display = ReturnType<typeof useDisplay>;

function Writing({ adm, a, display }: { adm: Admission; a: Engine; display: Display }) {
  const now = useNow(500);
  const [idx, setIdx] = useState(0);
  const [calc, setCalc] = useState(false);
  const [review, setReview] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const items = a.items;
  const item = items[idx]!;
  const enteredAt = useRef(Date.now());
  const paper = a.paper!;
  const tools = paper.permitted_tools ?? [];
  const remaining = a.endsAtLocal ? (a.endsAtLocal - now) / 1000 : null;
  const paused = !!a.view?.paused || a.view?.session_status === "paused";
  const locked = !!a.view?.locked_reason;
  const autoSubmitted = useRef(false);

  // Track time spent per question for item analysis (FR-AP-AN-02).
  const go = (i: number) => {
    if (i < 0 || i >= items.length || i === idx) return;
    a.addTime(item.id, (Date.now() - enteredAt.current) / 1000);
    enteredAt.current = Date.now();
    setIdx(i);
    document.getElementById("question")?.focus();
  };

  // Time up: submit what is saved. The server also closes the attempt at its own end time.
  useEffect(() => {
    if (remaining !== null && remaining <= 0 && !paused && !autoSubmitted.current) {
      autoSubmitted.current = true;
      void a.submit().catch(() => { autoSubmitted.current = false; });
    }
  }, [remaining, paused, a]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input, textarea, select, [contenteditable=true]")) return;
      if (e.altKey && e.key === "ArrowRight") { e.preventDefault(); go(idx + 1); }
      if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); go(idx - 1); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  const sections = useMemo(() => {
    const out: Array<{ name: string | null; items: Array<{ it: PaperItem; i: number }> }> = [];
    items.forEach((it, i) => {
      const last = out.at(-1);
      if (!last || last.name !== it.section) out.push({ name: it.section, items: [{ it, i }] });
      else last.items.push({ it, i });
    });
    return out;
  }, [items]);

  const r = a.responses[item.id];
  const answeredCount = items.filter((it) => isAnswered(a.responses[it.id]?.answer ?? null)).length;
  const flaggedCount = items.filter((it) => a.responses[it.id]?.flagged).length;
  const showSet = item.set_id && (idx === 0 || items[idx - 1]?.set_id !== item.set_id || true);
  const low = remaining !== null && remaining <= 300;
  const warn = remaining !== null && remaining <= 900;

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      {/* Top bar: who, what, the clock and the save state. Always visible. */}
      <header className="sticky top-0 z-30 flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-border bg-surface px-5 py-2.5">
        <div className="min-w-0">
          <p className="truncate font-semibold">{adm.assessment.subject_code} · {adm.assessment.name}</p>
          <p className="truncate text-sm text-muted">{adm.candidate.name} · {adm.candidate.student_no}{adm.candidate.seat_no ? ` · seat ${adm.candidate.seat_no}` : ""}</p>
        </div>
        <SaveBadge state={a.save} lastSaved={a.lastSaved} now={now} />
        <div className="ml-auto flex items-center gap-1.5">
          <IconBtn label="Smaller text" onClick={() => display.setScale((s) => Math.max(1, +(s - 0.125).toFixed(3)))}><AArrowDown aria-hidden className="size-5" /></IconBtn>
          <IconBtn label="Larger text" onClick={() => display.setScale((s) => Math.min(2, +(s + 0.125).toFixed(3)))}><AArrowUp aria-hidden className="size-5" /></IconBtn>
          <IconBtn label={display.contrast ? "Normal contrast" : "High contrast"} pressed={display.contrast} onClick={() => display.setContrast((c) => !c)}><Contrast aria-hidden className="size-5" /></IconBtn>
          {tools.some((t) => t.startsWith("calculator")) && <IconBtn label="Calculator" pressed={calc} onClick={() => setCalc((c) => !c)}><CalcIcon aria-hidden className="size-5" /></IconBtn>}
          {!document.fullscreenElement && document.documentElement.requestFullscreen && <IconBtn label="Full screen" onClick={() => void document.documentElement.requestFullscreen().catch(() => {})}><Maximize aria-hidden className="size-5" /></IconBtn>}
          <Button size="sm" variant={a.view?.hand_raised ? "primary" : "secondary"} icon={<Hand aria-hidden className="size-4" />}
            onClick={() => void a.raiseHand(!!a.view?.hand_raised).then(() => setNotice(a.view?.hand_raised ? null : "The invigilator has been asked to come to your seat."))}>
            {a.view?.hand_raised ? "Hand raised" : "Raise hand"}
          </Button>
        </div>
        <div role="timer" aria-live="off" aria-label="Time remaining" className={cx("flex min-w-32 items-center justify-center gap-2 rounded-xl px-4 py-2 text-xl font-semibold tabular-nums", low ? "bg-danger text-white" : warn ? "bg-warning-soft text-warning" : "bg-surface-muted")}>
          <Clock aria-hidden className="size-5" />{remaining === null ? "—" : fmt(remaining)}
        </div>
      </header>
      {low && remaining !== null && remaining > 0 && Math.floor(remaining) % 60 === 0 && <span className="sr-only" aria-live="assertive">{Math.ceil(remaining / 60)} minutes left</span>}
      {a.save === "offline" && (
        <div className="flex items-center gap-2 bg-warning-soft px-5 py-2 text-sm text-warning" role="status">
          <CloudOff aria-hidden className="size-4" />No connection. Keep writing: your answers are kept on this computer and sent when the network is back.
          {a.offlineUntil && <span className="ml-auto">Offline writing allowed until {new Date(a.offlineUntil).toLocaleTimeString("en-ZA")}</span>}
        </div>
      )}

      <div className="mx-auto grid w-full max-w-[1400px] flex-1 gap-6 px-5 py-6 lg:grid-cols-[260px_minmax(0,1fr)]">
        {/* Question navigator */}
        <nav aria-label="Questions" className="h-fit lg:sticky lg:top-24">
          <Card className="p-4">
            <div className="flex items-baseline justify-between"><h2 className="font-semibold">Questions</h2><span className="text-sm text-muted tabular-nums">{answeredCount}/{items.length} answered</span></div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-muted"><div className="h-full rounded-full bg-primary transition-all" style={{ width: `${(answeredCount / Math.max(1, items.length)) * 100}%` }} /></div>
            <div className="mt-4 flex max-h-[50vh] flex-col gap-4 overflow-y-auto">
              {sections.map((s, si) => (
                <div key={si}>
                  {s.name && <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">{s.name}</p>}
                  <ol className="grid grid-cols-5 gap-1.5">
                    {s.items.map(({ it, i }) => {
                      const rr = a.responses[it.id];
                      const done = isAnswered(rr?.answer ?? null);
                      return (
                        <li key={it.id}>
                          <button type="button" onClick={() => go(i)} aria-current={i === idx ? "step" : undefined}
                            aria-label={`Question ${i + 1}${done ? ", answered" : ", not answered"}${rr?.flagged ? ", flagged" : ""}`}
                            className={cx("relative grid h-10 w-full place-items-center rounded-lg text-sm font-semibold tabular-nums transition",
                              done ? "bg-primary text-on-primary" : "border border-border-strong bg-surface hover:bg-surface-muted",
                              i === idx && "ring-2 ring-highlight ring-offset-2 ring-offset-surface")}>
                            {i + 1}
                            {rr?.flagged && <Flag aria-hidden className="absolute -right-1 -top-1 size-3.5 fill-highlight text-highlight" />}
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-3 text-xs text-muted">
              <span className="inline-flex items-center gap-1"><span className="size-3 rounded bg-primary" />Answered</span>
              <span className="inline-flex items-center gap-1"><span className="size-3 rounded border border-border-strong" />Not yet</span>
              <span className="inline-flex items-center gap-1"><Flag aria-hidden className="size-3 fill-highlight text-highlight" />Flagged ({flaggedCount})</span>
            </div>
            <Button className="mt-4 w-full" onClick={() => { a.addTime(item.id, (Date.now() - enteredAt.current) / 1000); enteredAt.current = Date.now(); void a.flushNow(); setReview(true); }}>Review and submit</Button>
          </Card>
          {paper.instructions_html && (
            <details className="mt-4 rounded-[var(--radius-card)] border border-border bg-surface p-4 text-sm">
              <summary className="cursor-pointer font-medium">Instructions</summary>
              <Html html={paper.instructions_html} className="mt-2 text-muted" />
            </details>
          )}
        </nav>

        {/* The question */}
        <main className="exam-scale min-w-0">
          {notice && <div className="mb-4"><Alert tone="info" action={<button className="text-sm underline" onClick={() => setNotice(null)}>Dismiss</button>}>{notice}</Alert></div>}
          {showSet && item.set_stimulus && (
            <Card className="mb-4 border-l-4 border-l-info p-5">
              {item.set_title && <p className="mb-2 text-sm font-semibold text-info">{item.set_title}</p>}
              <Html html={item.set_stimulus} className="text-[1.0625em] leading-relaxed" />
            </Card>
          )}
          <Card className="p-6 md:p-8">
            <div className="flex flex-wrap items-center gap-3">
              <h1 id="question" tabIndex={-1} className="text-lg font-semibold outline-none">Question {idx + 1} <span className="font-normal text-muted">of {items.length}</span></h1>
              <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-sm font-medium tabular-nums">{Number(item.marks)} {Number(item.marks) === 1 ? "mark" : "marks"}</span>
              <button type="button" aria-pressed={!!r?.flagged} onClick={() => a.setAnswer(item.id, { flagged: !r?.flagged })}
                className={cx("ml-auto inline-flex min-h-10 items-center gap-2 rounded-lg border px-3 text-sm font-medium", r?.flagged ? "border-highlight bg-highlight-soft text-highlight" : "border-border hover:bg-surface-muted")}>
                <Flag aria-hidden className={cx("size-4", r?.flagged && "fill-current")} />{r?.flagged ? "Flagged for review" : "Flag for review"}
              </button>
            </div>
            <Html html={item.stem_html} className="mt-5 text-[1.125em] leading-relaxed" />
            <div className="mt-6">
              <AnswerInput key={item.id} item={item} value={r?.answer ?? null} allowPaste={paper.allow_paste} disabled={paused || locked}
                onChange={(v) => a.setAnswer(item.id, { answer: v })}
                onPasteBlocked={() => { a.logEvent("paste", { item: item.id }); setNotice("Pasting is not allowed in this exam. Type your answer."); }} />
            </div>
          </Card>
          <div className="mt-4 flex items-center justify-between gap-3">
            <Button variant="secondary" size="lg" disabled={idx === 0} icon={<ChevronLeft aria-hidden className="size-5" />} onClick={() => go(idx - 1)}>Previous</Button>
            <span className="hidden text-sm text-subtle md:block">Alt + arrow keys move between questions</span>
            {idx < items.length - 1
              ? <Button size="lg" onClick={() => go(idx + 1)}>Next<ChevronRight aria-hidden className="size-5" /></Button>
              : <Button size="lg" onClick={() => { void a.flushNow(); setReview(true); }}>Review and submit</Button>}
          </div>
        </main>
      </div>

      {calc && <Calculator onClose={() => setCalc(false)} />}
      {review && <ReviewDialog items={items} a={a} onClose={() => setReview(false)} onGo={(i) => { setReview(false); go(i); }} remaining={remaining} />}
      {(paused || locked) && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-canvas/95 p-6 backdrop-blur-sm" role="alertdialog" aria-modal aria-labelledby="hold-title">
          <div className="max-w-md text-center">
            <span className={cx("mx-auto grid size-16 place-items-center rounded-full", locked ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning")}>{locked ? <Lock aria-hidden className="size-8" /> : <PauseCircle aria-hidden className="size-8" />}</span>
            <h2 id="hold-title" className="mt-4 text-2xl font-semibold">{locked ? "Your exam is locked" : "The exam is paused"}</h2>
            <p className="mt-2 text-muted">{locked ? `${a.view?.locked_reason ?? "The invigilator locked this computer."} Raise your hand. The invigilator will unlock it.` : "The invigilator paused the exam for everyone. The clock has stopped. Your answers are saved."}</p>
          </div>
        </div>
      )}
    </div>
  );
}

function IconBtn({ label, onClick, pressed, children }: { label: string; onClick: () => void; pressed?: boolean; children: React.ReactNode }) {
  return <button type="button" aria-label={label} title={label} aria-pressed={pressed} onClick={onClick} className={cx("grid size-10 place-items-center rounded-lg border text-muted hover:text-text", pressed ? "border-primary bg-primary-soft text-primary" : "border-transparent hover:bg-surface-muted")}>{children}</button>;
}

function SaveBadge({ state, lastSaved, now }: { state: string; lastSaved: number | null; now: number }) {
  const ago = lastSaved ? Math.round((now - lastSaved) / 1000) : null;
  const map = {
    saved: { icon: <CheckCircle2 aria-hidden className="size-4" />, text: ago !== null ? (ago < 10 ? "All answers saved" : `Saved ${ago < 60 ? `${ago}s` : `${Math.floor(ago / 60)} min`} ago`) : "All answers saved", cls: "text-success" },
    saving: { icon: <Loader2 aria-hidden className="size-4 animate-spin" />, text: "Saving…", cls: "text-muted" },
    pending: { icon: <Cloud aria-hidden className="size-4" />, text: "Changes waiting to save", cls: "text-muted" },
    offline: { icon: <CloudOff aria-hidden className="size-4" />, text: "Saved on this computer", cls: "text-warning" },
  } as const;
  const s = map[state as keyof typeof map] ?? map.saved;
  return <span role="status" className={cx("inline-flex items-center gap-1.5 text-sm font-medium", s.cls)}>{s.icon}{s.text}</span>;
}

/* ───────────────────────── Review and submit ───────────────────────── */

function ReviewDialog({ items, a, onClose, onGo, remaining }: { items: PaperItem[]; a: Engine; onClose: () => void; onGo: (i: number) => void; remaining: number | null }) {
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const unanswered = items.map((it, i) => ({ it, i })).filter(({ it }) => !isAnswered(a.responses[it.id]?.answer ?? null));
  const flagged = items.map((it, i) => ({ it, i })).filter(({ it }) => a.responses[it.id]?.flagged);
  const submit = async () => {
    setBusy(true); setErr(null);
    try { await a.submit(); } catch (e) { setErr(e); setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && !busy && onClose()} wide title="Review your answers" description={remaining !== null ? `You have ${fmt(remaining)} left. You cannot change your answers after you submit.` : "You cannot change your answers after you submit."}
      footer={<><Button variant="secondary" onClick={onClose} disabled={busy}>Back to the exam</Button><Button loading={busy} disabled={!sure} onClick={() => void submit()}>Submit my exam</Button></>}>
      <div className="flex flex-col gap-4">
        {!!err && <Alert tone="danger">{message(err)}</Alert>}
        <div className="grid grid-cols-3 gap-3 text-center">
          <div className="rounded-xl bg-success-soft p-3"><p className="text-2xl font-semibold tabular-nums text-success">{items.length - unanswered.length}</p><p className="text-sm text-muted">Answered</p></div>
          <div className={cx("rounded-xl p-3", unanswered.length ? "bg-warning-soft" : "bg-surface-muted")}><p className={cx("text-2xl font-semibold tabular-nums", unanswered.length > 0 && "text-warning")}>{unanswered.length}</p><p className="text-sm text-muted">Not answered</p></div>
          <div className="rounded-xl bg-highlight-soft p-3"><p className="text-2xl font-semibold tabular-nums text-highlight">{flagged.length}</p><p className="text-sm text-muted">Flagged</p></div>
        </div>
        {unanswered.length > 0 && <Jump title="Not answered" list={unanswered} onGo={onGo} icon={<CircleDashed aria-hidden className="size-3.5" />} />}
        {flagged.length > 0 && <Jump title="Flagged for review" list={flagged} onGo={onGo} icon={<Flag aria-hidden className="size-3.5" />} />}
        {a.save !== "saved" && <Alert tone="warning">{a.save === "offline" ? "Some answers are only on this computer. They are sent with your submission." : "Your latest changes are still saving. They are included when you submit."}</Alert>}
        <label className="flex items-start gap-3 rounded-lg border border-border p-3">
          <input type="checkbox" className="mt-1 size-5 accent-[var(--color-primary)]" checked={sure} onChange={(e) => setSure(e.target.checked)} />
          <span>I have finished and want to submit. I understand I cannot return to the exam.</span>
        </label>
      </div>
    </Dialog>
  );
}

function Jump({ title, list, onGo, icon }: { title: string; list: Array<{ i: number }>; onGo: (i: number) => void; icon: React.ReactNode }) {
  return (
    <div><p className="mb-2 flex items-center gap-1.5 text-sm font-medium">{icon}{title}</p>
      <div className="flex flex-wrap gap-1.5">{list.map(({ i }) => <button key={i} type="button" onClick={() => onGo(i)} className="min-h-9 min-w-10 rounded-lg border border-border px-2 text-sm font-semibold tabular-nums hover:bg-surface-muted">{i + 1}</button>)}</div>
    </div>
  );
}

/* ───────────────────────── After ───────────────────────── */

function Done({ adm, receipt, submittedAt, receiptRef }: { adm: Admission; receipt: Receipt | null; submittedAt: string | null; receiptRef: string | null }) {
  const finish = () => { examAuth.getState().clear(); try { sessionStorage.clear(); } catch { /* ignore */ } window.location.assign("/"); };
  const ref = receipt?.receipt_ref ?? receiptRef;
  return (
    <Frame>
      <div className="text-center">
        <span className="mx-auto grid size-16 place-items-center rounded-full bg-success-soft text-success"><CheckCircle2 aria-hidden className="size-9" /></span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight">Your exam is submitted</h1>
        <p className="mt-2 text-muted">{adm.assessment.subject_code} · {adm.assessment.name}</p>
      </div>
      <Card className="mt-8 p-6 print:shadow-none">
        <p className="text-xs font-semibold uppercase tracking-wider text-subtle">Submission receipt</p>
        <p className="mt-1 font-mono text-2xl font-semibold tracking-wider">{ref ?? "—"}</p>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
          <div><dt className="text-subtle">Candidate</dt><dd className="font-medium">{adm.candidate.name}</dd></div>
          <div><dt className="text-subtle">Student number</dt><dd className="font-medium tabular-nums">{adm.candidate.student_no}</dd></div>
          <div><dt className="text-subtle">Submitted</dt><dd className="font-medium">{formatDateTime(receipt?.submitted_at ?? submittedAt ?? new Date().toISOString())}</dd></div>
          {receipt && <div><dt className="text-subtle">Questions answered</dt><dd className="font-medium tabular-nums">{receipt.items_answered} of {receipt.items_total}</dd></div>}
          {receipt && <div className="col-span-2"><dt className="text-subtle">Answer fingerprint</dt><dd className="truncate font-mono text-xs">{receipt.responses_digest}</dd></div>}
        </dl>
        <p className="mt-4 text-sm text-muted">Write the receipt number down or take the printout. You can also see it in the student app under Exams.</p>
      </Card>
      <div className="mt-6 flex justify-center gap-3 print:hidden">
        <Button variant="secondary" icon={<Printer aria-hidden className="size-4" />} onClick={() => window.print()}>Print receipt</Button>
        <Button onClick={finish}>Finish</Button>
      </div>
    </Frame>
  );
}

function Blocked({ adm, error, locked }: { adm: Admission; error: unknown; locked: string | null }) {
  return (
    <Frame>
      <span className="grid size-14 place-items-center rounded-full bg-warning-soft text-warning"><TriangleAlert aria-hidden className="size-7" /></span>
      <h1 className="mt-4 text-2xl font-semibold">{locked ? "Your exam is locked" : "We could not open your exam"}</h1>
      <p className="mt-2 text-muted">{locked ?? message(error)}</p>
      <p className="mt-4 text-muted">Raise your hand. The invigilator can help, and your saved answers are safe.</p>
      <div className="mt-6 flex gap-3">
        <Button onClick={() => window.location.reload()}>Try again</Button>
        <Button variant="secondary" onClick={() => { examAuth.getState().clear(); window.location.assign("/"); }}>Use a new token</Button>
      </div>
      <p className="mt-8 text-sm text-subtle">{adm.candidate.name} · {adm.assessment.subject_code}</p>
    </Frame>
  );
}
