import { get, post, type Me } from "@assess/api-client";
import { Alert, Badge, Button, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton, useToast } from "@assess/ui";
import { formatDate, formatTime, human } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, ChevronRight, MapPin, MonitorPlay, Users } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { auth, hasRole, ROLE } from "../../lib/auth";
import { fieldErrors, message } from "../../lib/errors";
import { useStaff, useVenues } from "../../lib/refs";
import { Status } from "../../lib/ui";
import type { AssessmentRow } from "../assessments/AssessmentsPage";

export interface SessionRow {
  id: string; name: string; starts_at: string; duration_min: number; status: string; started_at: string | null; closed_at: string | null; extension_min: number;
  package_ready: boolean; is_practice: boolean; assessment_id: string; assessment_name: string; subject_code: string; subject_name: string; venue_id: string;
  venue_name: string; capacity: number; candidates: number; present: number; submitted: number; invigilators: Array<{ id: string; name: string; role: string }>;
}

const LIVE = ["open", "started", "paused"];

/** A-13: the exam timetable for the period, grouped by day. */
export function SessionsPage() {
  const me = auth((s) => s.me) as Me;
  const nav = useNavigate();
  const [when, setWhen] = useState<"upcoming" | "past" | "all">("upcoming");
  const [creating, setCreating] = useState(false);
  const now = new Date();
  const q = useQuery({
    queryKey: ["sessions", "list", when],
    queryFn: () => get<SessionRow[]>("/sessions", when === "upcoming" ? { from_: new Date(now.getTime() - 12 * 3600_000).toISOString() } : when === "past" ? { to: now.toISOString() } : {}),
  });
  const rows = [...(q.data ?? [])].sort((a, b) => (when === "past" ? b.starts_at.localeCompare(a.starts_at) : a.starts_at.localeCompare(b.starts_at)));
  const days = rows.reduce<Array<{ day: string; rows: SessionRow[] }>>((acc, s) => {
    const d = formatDate(s.starts_at);
    const last = acc[acc.length - 1];
    if (last?.day === d) last.rows.push(s); else acc.push({ day: d, rows: [s] });
    return acc;
  }, []);
  const canInvigilate = hasRole(me, ...ROLE.invigilate);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Sessions" subtitle="Where and when each paper is written, who is entered and who invigilates."
        actions={hasRole(me, "exam_officer") ? <Button icon={<CalendarPlus aria-hidden className="size-4" />} onClick={() => setCreating(true)}>Schedule a session</Button> : undefined} />
      <div role="tablist" aria-label="Show" className="flex w-fit gap-1 rounded-lg bg-surface-muted p-1">
        {(["upcoming", "past", "all"] as const).map((w) => (
          <button key={w} role="tab" aria-selected={when === w} onClick={() => setWhen(w)}
            className={`min-h-9 rounded-md px-4 text-sm font-medium ${when === w ? "bg-surface shadow-[var(--shadow-card)]" : "text-muted hover:text-text"}`}>{human(w)}</button>
        ))}
      </div>
      {q.isPending ? <Skeleton className="h-64" /> : q.isError ? <Alert tone="danger">{message(q.error)}</Alert> : days.length === 0 ? (
        <EmptyState title="No sessions">{when === "upcoming" ? "Nothing is scheduled from today onwards." : "No sessions to show."}</EmptyState>
      ) : days.map((d) => (
        <section key={d.day} aria-label={d.day} className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold text-muted">{new Date(d.rows[0]!.starts_at).toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" })}</h2>
          <ul className="overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface shadow-[var(--shadow-card)]">
            {d.rows.map((s) => {
              const live = LIVE.includes(s.status);
              return (
                <li key={s.id} className="border-t border-border first:border-0">
                  <Link to={live && canInvigilate ? `/invigilate/${s.id}` : `/sessions/${s.id}`} className="group flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 hover:bg-surface-muted/60 sm:flex-nowrap">
                    <span className="w-16 shrink-0">
                      <span className="block text-lg font-semibold tabular-nums">{formatTime(s.starts_at)}</span>
                      <span className="block text-xs text-subtle">{s.duration_min + s.extension_min} min</span>
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{s.assessment_name}</span>
                      <span className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted">
                        <span className="inline-flex items-center gap-1"><MapPin aria-hidden className="size-3.5" />{s.venue_name}</span>
                        <span className="inline-flex items-center gap-1"><Users aria-hidden className="size-3.5" />{live || s.status === "closed" ? `${s.present}/${s.candidates} present · ${s.submitted} submitted` : `${s.candidates} of ${s.capacity} seats`}</span>
                        {s.invigilators.length > 0 && <span>{s.invigilators.map((i) => i.name.split(" ")[0]).join(", ")}</span>}
                      </span>
                    </span>
                    <span className="flex items-center gap-2">
                      {!s.package_ready && ["scheduled", "released"].includes(s.status) && <Badge tone="warning">Paper not released</Badge>}
                      {s.is_practice && <Badge tone="info">Practice</Badge>}
                      {live ? <Badge tone="success"><MonitorPlay aria-hidden className="mr-1 inline size-3" />Live</Badge> : <Status value={s.status} />}
                      <ChevronRight aria-hidden className="size-4 text-subtle group-hover:text-text" />
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      {creating && <CreateSession onClose={() => setCreating(false)} onCreated={(id) => nav(`/sessions/${id}`)} />}
    </div>
  );
}

function CreateSession({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const assessments = useQuery({ queryKey: ["assessments", ""], queryFn: () => get<AssessmentRow[]>("/assessments") });
  const venues = useVenues();
  const invigilators = useStaff("invigilator");
  const [f, setF] = useState({ assessment_id: "", venue_id: "", date: "", time: "09:00", duration_min: "", chief: "", others: [] as string[] });
  const a = assessments.data?.find((x) => x.id === f.assessment_id);
  const m = useMutation({
    mutationFn: () => post<{ id: string }>("/sessions", {
      assessment_id: f.assessment_id, venue_id: f.venue_id, starts_at: new Date(`${f.date || a?.exam_on}T${f.time}:00`).toISOString(),
      duration_min: f.duration_min ? Number(f.duration_min) : null, chief_invigilator_id: f.chief || null, invigilator_ids: [f.chief, ...f.others].filter(Boolean),
    }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["sessions"] }); toast("Session scheduled"); onCreated(r.id); },
  });
  const e = fieldErrors(m.error);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Schedule a session" wide description="Candidates are entered from the student system when you open the session page."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!f.assessment_id || !f.venue_id || !(f.date || a?.exam_on)} onClick={() => m.mutate()}>Schedule</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="Assessment" required error={e.assessment_id} className="sm:col-span-2">
          {(p) => <Select {...p} value={f.assessment_id} onChange={(ev) => setF({ ...f, assessment_id: ev.target.value })}>
            <option value="">Choose…</option>
            {assessments.data?.filter((x) => !["released", "approved"].includes(x.status)).map((x) => <option key={x.id} value={x.id}>{x.subject_code} · {x.name}</option>)}
          </Select>}
        </Field>
        <Field label="Venue" required error={e.venue_id}>
          {(p) => <Select {...p} value={f.venue_id} onChange={(ev) => setF({ ...f, venue_id: ev.target.value })}>
            <option value="">Choose…</option>
            {venues.data?.map((v) => <option key={v.id} value={v.id}>{v.name} · {v.campus} · {v.capacity} seats{v.kind === "computer_lab" ? " · lab" : ""}</option>)}
          </Select>}
        </Field>
        <Field label="Duration (minutes)" hint={a?.duration_min ? `Defaults to ${a.duration_min}` : undefined} error={e.duration_min}>
          {(p) => <Input {...p} inputMode="numeric" value={f.duration_min} onChange={(ev) => setF({ ...f, duration_min: ev.target.value })} />}
        </Field>
        <Field label="Date" required hint={a?.exam_on ? `Planned for ${formatDate(a.exam_on)}` : undefined} error={e.starts_at}>
          {(p) => <Input {...p} type="date" value={f.date || a?.exam_on || ""} onChange={(ev) => setF({ ...f, date: ev.target.value })} />}
        </Field>
        <Field label="Start time" required>{(p) => <Input {...p} type="time" value={f.time} onChange={(ev) => setF({ ...f, time: ev.target.value })} />}</Field>
        <Field label="Chief invigilator">
          {(p) => <Select {...p} value={f.chief} onChange={(ev) => setF({ ...f, chief: ev.target.value })}><option value="">Assign later</option>{invigilators.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</Select>}
        </Field>
        <Field label="Other invigilators">
          {(p) => <Select {...p} multiple className="h-24" value={f.others} onChange={(ev) => setF({ ...f, others: Array.from(ev.target.selectedOptions, (o) => o.value) })}>{invigilators.data?.filter((s) => s.id !== f.chief).map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</Select>}
        </Field>
      </div>
    </Dialog>
  );
}
