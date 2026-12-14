import { get, post, type Me } from "@assess/api-client";
import { Alert, Badge, Button, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton, useToast } from "@assess/ui";
import { formatDate, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, ClipboardList, Monitor, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { auth, hasRole } from "../../lib/auth";
import { fieldErrors, message } from "../../lib/errors";
import { usePeriods } from "../../lib/refs";
import { Status } from "../../lib/ui";

export interface AssessmentRow {
  id: string; name: string; kind: string; delivery: string; weight_pct: string; total_marks: string; duration_min: number | null; pass_mark_pct: string;
  status: string; exam_on: string | null; ai_suggestions_enabled: boolean; is_supplementary: boolean; subject_id: string; subject_code: string;
  subject_name: string; department: string; period_name: string; papers: Array<{ id: string; form_code: string; status: string }>; sessions: number;
}

const STAGES = ["planned", "paper_in_progress", "scheduled", "written", "marking", "approved", "released"];

/** A-07: assessments in the period, with where each one is in its life cycle. */
export function AssessmentsPage() {
  const me = auth((s) => s.me) as Me;
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const q = useQuery({ queryKey: ["assessments", status], queryFn: () => get<AssessmentRow[]>("/assessments", { status: status || undefined }) });
  const rows = q.data ?? [];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Assessments" subtitle="Each assessment moves from planning to a paper, a session, marking and released results."
        actions={hasRole(me, "hod") ? <Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setCreating(true)}>New assessment</Button> : undefined} />

      <div role="tablist" aria-label="Filter by stage" className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
        {["", ...STAGES].map((s) => (
          <button key={s || "all"} role="tab" aria-selected={status === s} onClick={() => setStatus(s)}
            className={`min-h-9 shrink-0 rounded-full px-3.5 text-sm font-medium transition ${status === s ? "bg-text text-canvas" : "bg-surface text-muted ring-1 ring-border hover:text-text"}`}>
            {s ? human(s) : "All"}
          </button>
        ))}
      </div>

      {q.isPending ? <div className="grid gap-3 md:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-40" />)}</div>
        : q.isError ? <Alert tone="danger">{message(q.error)}</Alert>
        : rows.length === 0 ? <EmptyState icon={<ClipboardList aria-hidden className="size-8" />} title="No assessments here">Assessments for your subjects appear here once the head of department plans them.</EmptyState>
        : (
          <ul className="grid gap-3 md:grid-cols-2">
            {rows.map((a) => {
              const stage = Math.max(0, STAGES.indexOf(a.status));
              return (
                <li key={a.id}>
                  <Link to={`/assessments/${a.id}`} className="flex h-full flex-col gap-3 rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)] transition hover:border-border-strong hover:shadow-[var(--shadow-raised)]">
                    <div className="flex items-start gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-semibold uppercase tracking-wider text-primary">{a.subject_code}</p>
                        <p className="mt-0.5 font-semibold leading-snug">{a.name}</p>
                      </div>
                      <Status value={a.status} />
                    </div>
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
                      <span className="inline-flex items-center gap-1"><CalendarDays aria-hidden className="size-4" />{a.exam_on ? formatDate(a.exam_on) : "No date"}</span>
                      <span className="inline-flex items-center gap-1"><Monitor aria-hidden className="size-4" />{human(a.delivery)}</span>
                      <span>{num(a.total_marks)} marks{a.duration_min ? ` · ${a.duration_min} min` : ""}</span>
                      <span>{num(a.weight_pct)}% of the final mark</span>
                    </div>
                    <div className="mt-auto">
                      <div className="flex gap-1" aria-hidden>
                        {STAGES.map((s, i) => <span key={s} className={`h-1.5 flex-1 rounded-full ${i <= stage ? "bg-primary" : "bg-surface-muted"}`} />)}
                      </div>
                      <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-subtle">
                        Stage {stage + 1} of {STAGES.length}
                        {a.papers.map((p) => <Badge key={p.id} tone="neutral">Form {p.form_code}: {human(p.status)}</Badge>)}
                        {a.is_supplementary && <Badge tone="info">Supplementary</Badge>}
                      </p>
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      {creating && <CreateDialog me={me} onClose={() => setCreating(false)} onCreated={(id) => nav(`/assessments/${id}`)} />}
    </div>
  );
}

function CreateDialog({ me, onClose, onCreated }: { me: Me; onClose: () => void; onCreated: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const periods = usePeriods();
  const [f, setF] = useState({
    subject_id: me.subjects[0]?.id ?? "", period_id: "", name: "", kind: "exam", delivery: "computer_lab", weight_pct: "60", total_marks: "100",
    duration_min: "120", pass_mark_pct: "50", exam_on: "",
  });
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));
  const period = f.period_id || periods.data?.find((p) => p.current)?.id || "";
  const m = useMutation({
    mutationFn: () => post<{ id: string }>("/assessments", {
      ...f, period_id: period, duration_min: f.duration_min ? Number(f.duration_min) : null, exam_on: f.exam_on || null, config: {},
    }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["assessments"] }); toast("Assessment planned"); onCreated(r.id); },
  });
  const e = fieldErrors(m.error);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Plan an assessment" wide
      description="The lecturer can then set the blueprint and build the paper."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!f.name.trim() || !period} onClick={() => m.mutate()}>Create</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="Subject" required error={e.subject_id}>{(p) => <Select {...p} value={f.subject_id} onChange={(ev) => set("subject_id", ev.target.value)}>{me.subjects.map((s) => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}</Select>}</Field>
        <Field label="Period" required error={e.period_id}>{(p) => <Select {...p} value={period} onChange={(ev) => set("period_id", ev.target.value)}>{periods.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
        <Field label="Name" required error={e.name} className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={(ev) => set("name", ev.target.value)} placeholder="e.g. Mathematics N4 · November examination" />}</Field>
        <Field label="Kind" required>{(p) => <Select {...p} value={f.kind} onChange={(ev) => set("kind", ev.target.value)}>{["exam", "test", "assignment", "practical", "portfolio"].map((k) => <option key={k} value={k}>{human(k)}</option>)}</Select>}</Field>
        <Field label="Delivery" required>{(p) => <Select {...p} value={f.delivery} onChange={(ev) => set("delivery", ev.target.value)}>{["computer_lab", "paper", "take_home", "practical"].map((k) => <option key={k} value={k}>{human(k)}</option>)}</Select>}</Field>
        <Field label="Total marks" required error={e.total_marks}>{(p) => <Input {...p} inputMode="decimal" value={f.total_marks} onChange={(ev) => set("total_marks", ev.target.value)} />}</Field>
        <Field label="Weight in the final mark (%)" required error={e.weight_pct}>{(p) => <Input {...p} inputMode="decimal" value={f.weight_pct} onChange={(ev) => set("weight_pct", ev.target.value)} />}</Field>
        <Field label="Duration (minutes)" error={e.duration_min}>{(p) => <Input {...p} inputMode="numeric" value={f.duration_min} onChange={(ev) => set("duration_min", ev.target.value)} />}</Field>
        <Field label="Exam date" error={e.exam_on}>{(p) => <Input {...p} type="date" value={f.exam_on} onChange={(ev) => set("exam_on", ev.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}
