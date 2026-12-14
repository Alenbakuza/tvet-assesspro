import { download, get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, DataTable, DescriptionList, Dialog, Field, Input, PageHeader, SectionCard, Textarea, Timeline, useToast, type ColumnDef } from "@assess/ui";
import { formatDateTime, formatTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CircleCheck, CircleX, FileDown, MonitorPlay, PackageCheck, RefreshCw, Shuffle, XCircle } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { message } from "../../lib/errors";
import { QueryView, Status } from "../../lib/ui";

export interface Candidate {
  id: string; student_id: string; student_no: string; name: string; candidate_code: string; seat_no: number | null; status: string; extra_minutes: number;
  entry_source: string; token_issued_at: string | null; token_used_at: string | null; workstation: string | null; attempt_id: string | null; attempt_status: string | null;
  ends_at: string | null; submitted_at: string | null; last_seen_at: string | null; accommodations: string[] | null;
}
export interface SessionDetail {
  id: string; name: string; status: string; starts_at: string; duration_min: number; started_at: string | null; paused_at: string | null; closed_at: string | null;
  extension_min: number; key_released_at: string | null; row_version: number; package_ready: boolean; package_sha256: string | null; assessment_id: string;
  assessment_name: string; total_marks: string; subject_code: string; subject_name: string; venue_id: string; venue_name: string; capacity: number; venue_kind: string;
  layout_cols: number; seb_config_name: string | null; form_code: string | null; paper_version: number | null; candidates: Candidate[];
  invigilators: Array<{ id: string; name: string; role: string }>; events: Array<{ action: string; at: string; reason: string | null; detail: Record<string, unknown> | null; actor: string }>;
  allowed_actions: string[]; can: Record<string, boolean>;
}
interface Diff { add: Array<{ student_id: string; student_no: string; name: string }>; withdraw: Array<{ id: string; student_no: string; name: string }>; not_in_sis: unknown[]; unchanged: number }
interface Readiness { workstations: Array<{ id: string; label: string; seat_no: number | null; checked_at: string | null; checks: Record<string, boolean>; status: string }>; summary: Record<string, number>; package_ready: boolean }

/** A-14 session set-up and A-15 entries: candidates, seats, invigilators, readiness, and releasing the paper. */
export function SessionPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["sessions", id], queryFn: () => get<SessionDetail>(`/sessions/${id}`) });
  return <QueryView query={q}>{(s) => <View s={s} />}</QueryView>;
}

function View({ s }: { s: SessionDetail }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const toast = useToast();
  const [dialog, setDialog] = useState<null | "entries" | "cancel">(null);
  const refresh = () => void qc.invalidateQueries({ queryKey: ["sessions"] });
  const release = useMutation({ mutationFn: () => post(`/sessions/${s.id}/release`, {}), onSuccess: () => { refresh(); toast("Paper released to this session"); } });
  const autoSeat = useMutation({
    mutationFn: () => {
      const sorted = [...s.candidates].filter((c) => c.status !== "withdrawn").sort((a, b) => a.student_no.localeCompare(b.student_no));
      return put(`/sessions/${s.id}/seats`, { seats: sorted.map((c, i) => ({ candidate_id: c.id, seat_no: i + 1 })) });
    },
    onSuccess: () => { refresh(); toast("Seats allocated by student number"); },
  });
  const letters = useMutation({ mutationFn: () => download(`/sessions/${s.id}/admission-letters.pdf`, `Admission letters ${s.subject_code}.pdf`) });
  const live = ["open", "started", "paused"].includes(s.status);
  const active = s.candidates.filter((c) => c.status !== "withdrawn");

  const cols = useMemo<Array<ColumnDef<Candidate, any>>>(() => [
    { accessorKey: "seat_no", header: "Seat", cell: (c) => <span className="tabular-nums font-medium">{c.getValue() ?? "—"}</span> },
    { accessorKey: "name", header: "Candidate", cell: (c) => <span><span className="font-medium">{c.row.original.name}</span><span className="block text-xs text-muted">{c.row.original.student_no}</span></span> },
    { accessorKey: "candidate_code", header: "Code", cell: (c) => <span className="font-mono text-sm">{c.getValue()}</span> },
    { id: "acc", header: "Accommodations", cell: (c) => c.row.original.accommodations?.length ? <span className="flex flex-wrap gap-1">{c.row.original.accommodations.map((a) => <Badge key={a} tone="info">{a}</Badge>)}</span> : <span className="text-subtle">—</span> },
    { accessorKey: "status", header: "Status", cell: (c) => <Status value={c.row.original.attempt_status ?? c.row.original.status} /> },
    { accessorKey: "entry_source", header: "Entered by", cell: (c) => <span className="text-sm text-muted">{c.getValue() === "sis" ? "Student system" : human(c.getValue())}</span> },
  ], []);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/sessions" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Sessions</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{s.subject_code} · {s.venue_name}<Status value={s.status} /></span>}
        subtitle={`${new Date(s.starts_at).toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" })} at ${formatTime(s.starts_at)} · ${s.duration_min + s.extension_min} minutes · ${s.assessment_name}`}
        actions={<>
          {s.allowed_actions.includes("cancel") && s.can.update && <Button variant="ghost" icon={<XCircle aria-hidden className="size-4" />} onClick={() => setDialog("cancel")}>Cancel session</Button>}
          <Button variant="secondary" icon={<FileDown aria-hidden className="size-4" />} loading={letters.isPending} onClick={() => letters.mutate()}>Admission letters</Button>
          {s.can.release && s.allowed_actions.includes("release") && <Button icon={<PackageCheck aria-hidden className="size-4" />} loading={release.isPending} onClick={() => release.mutate()}>{s.package_ready ? "Re-release paper" : "Release paper"}</Button>}
          {live && s.can.attend && <Button icon={<MonitorPlay aria-hidden className="size-4" />} onClick={() => nav(`/invigilate/${s.id}`)}>Open live monitor</Button>}
        </>}
      />
      {release.isError && <Alert tone="danger" title="The paper was not released">{message(release.error)}</Alert>}
      {letters.isError && <Alert tone="danger">{message(letters.error)}</Alert>}
      {!s.package_ready && s.status === "scheduled" && <Alert tone="warning" title="The paper is not released to this session yet">Release it once the paper is approved. The encrypted paper is then prepared for the lab; the key is only released when the session starts.</Alert>}

      <div className="grid gap-3 sm:grid-cols-4">
        {[["Entered", active.length, `of ${s.capacity} seats`], ["Seated", active.filter((c) => c.seat_no).length, "have a seat number"], ["With accommodations", active.filter((c) => c.accommodations?.length).length, "approved for this session"], ["Present", active.filter((c) => c.status === "present").length, live || s.status === "closed" ? "signed in at the door" : "on the day"]].map(([l, v, h]) => (
          <Card key={l as string} className="p-4"><p className="text-sm text-muted">{l}</p><p className="mt-1 text-2xl font-semibold tabular-nums">{v}</p><p className="text-xs text-subtle">{h}</p></Card>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <SectionCard title="Candidates" action={s.can.update && !live && s.status !== "closed" ? (
          <span className="flex gap-2">
            {s.can.import_entries && <Button size="sm" variant="secondary" icon={<RefreshCw aria-hidden className="size-4" />} onClick={() => setDialog("entries")}>Sync entries</Button>}
            <Button size="sm" variant="secondary" icon={<Shuffle aria-hidden className="size-4" />} loading={autoSeat.isPending} onClick={() => autoSeat.mutate()}>Allocate seats</Button>
          </span>
        ) : undefined}>
          {autoSeat.isError && <div className="mb-3"><Alert tone="danger">{message(autoSeat.error)}</Alert></div>}
          <DataTable data={s.candidates} columns={cols} caption="Candidates entered for this session" />
        </SectionCard>
        <aside className="flex flex-col gap-5">
          <Card className="p-5">
            <DescriptionList items={[
              ["Paper", s.form_code ? `Form ${s.form_code}, version ${s.paper_version}` : "Not released"],
              ["Package", s.package_ready ? <span key="p" className="font-mono text-xs">{s.package_sha256?.slice(0, 16)}…</span> : "Not prepared"],
              ["Key released", s.key_released_at ? formatDateTime(s.key_released_at) : "At start"],
              ["Lockdown", s.seb_config_name ?? "None"],
              ["Total", `${num(s.total_marks, 0)} marks`],
            ]} />
          </Card>
          <SectionCard title="Invigilators">
            <ul className="flex flex-col gap-2 text-sm">{s.invigilators.map((i) => <li key={i.id} className="flex items-center justify-between"><span>{i.name}</span>{i.role === "chief" ? <Badge tone="info">Chief</Badge> : <span className="text-muted">Invigilator</span>}</li>)}</ul>
            {!s.invigilators.length && <p className="text-sm text-muted">None assigned.</p>}
          </SectionCard>
          {s.venue_kind === "computer_lab" && <ReadinessCard sessionId={s.id} />}
          {s.events.length > 0 && (
            <SectionCard title="Session log">
              <Timeline items={s.events.slice(0, 12).map((e) => ({ title: `${human(e.action)} · ${e.actor}`, meta: `${formatDateTime(e.at)}${e.reason ? ` · ${e.reason}` : ""}`, done: true }))} />
            </SectionCard>
          )}
        </aside>
      </div>
      {dialog === "entries" && <EntriesDialog sessionId={s.id} onClose={() => setDialog(null)} onDone={() => { refresh(); setDialog(null); toast("Entries updated"); }} />}
      {dialog === "cancel" && <CancelDialog sessionId={s.id} onClose={() => setDialog(null)} onDone={() => { refresh(); setDialog(null); toast("Session cancelled"); }} />}
    </div>
  );
}

function ReadinessCard({ sessionId }: { sessionId: string }) {
  const q = useQuery({ queryKey: ["sessions", sessionId, "readiness"], queryFn: () => get<Readiness>(`/sessions/${sessionId}/readiness`) });
  if (!q.data) return null;
  const { summary, workstations } = q.data;
  return (
    <SectionCard title="Lab readiness">
      <p className="mb-3 text-sm text-muted">Each workstation runs a check from the exam client: browser lockdown, clock, network and the paper package.</p>
      <div className="mb-3 flex flex-wrap gap-2 text-sm">
        <Badge tone="success">{summary.pass ?? 0} ready</Badge><Badge tone="danger">{summary.fail ?? 0} failed</Badge><Badge tone="warning">{summary.stale ?? 0} stale</Badge><Badge>{summary.not_checked ?? 0} not checked</Badge>
      </div>
      <div className="grid grid-cols-6 gap-1.5" role="list" aria-label="Workstations">
        {workstations.map((w) => (
          <span key={w.id} role="listitem" title={`${w.label}: ${human(w.status)}`}
            className={`grid h-8 place-items-center rounded text-[10px] font-semibold ${w.status === "pass" ? "bg-success-soft text-success" : w.status === "fail" ? "bg-danger-soft text-danger" : w.status === "stale" ? "bg-warning-soft text-warning" : "bg-surface-muted text-subtle"}`}>
            {w.status === "pass" ? <CircleCheck aria-hidden className="size-3.5" /> : w.status === "fail" ? <CircleX aria-hidden className="size-3.5" /> : w.label.split("-").pop()}
            <span className="sr-only">{w.label} {human(w.status)}</span>
          </span>
        ))}
      </div>
    </SectionCard>
  );
}

function EntriesDialog({ sessionId, onClose, onDone }: { sessionId: string; onClose: () => void; onDone: () => void }) {
  const q = useQuery({ queryKey: ["sessions", sessionId, "diff"], queryFn: () => get<Diff>(`/sessions/${sessionId}/entries/diff`) });
  const [reason, setReason] = useState("");
  const m = useMutation({ mutationFn: () => post(`/sessions/${sessionId}/entries/import`, { apply_all: true, reason: reason || null }), onSuccess: onDone });
  const d = q.data;
  const changes = d ? d.add.length + d.withdraw.length : 0;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Sync entries from the student system" wide
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button>{changes > 0 && <Button loading={m.isPending} onClick={() => m.mutate()}>Apply {changes} change{changes === 1 ? "" : "s"}</Button>}</>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      {!d ? <p className="text-sm text-muted">Comparing with the student system…</p> : changes === 0 ? (
        <Alert tone="success" title="Entries match the student system">{d.unchanged} candidates, nothing to change.</Alert>
      ) : (
        <div className="flex flex-col gap-4">
          {d.add.length > 0 && <div><p className="mb-1 text-sm font-semibold">To enter ({d.add.length})</p><ul className="text-sm text-muted">{d.add.map((a) => <li key={a.student_id}>{a.name} · {a.student_no}</li>)}</ul></div>}
          {d.withdraw.length > 0 && <div><p className="mb-1 text-sm font-semibold">To withdraw ({d.withdraw.length})</p><ul className="text-sm text-muted">{d.withdraw.map((a) => <li key={a.id}>{a.name} · {a.student_no}</li>)}</ul></div>}
          <Field label="Note for the log">{(f) => <Input {...f} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
        </div>
      )}
    </Dialog>
  );
}

function CancelDialog({ sessionId, onClose, onDone }: { sessionId: string; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const m = useMutation({ mutationFn: () => post(`/sessions/${sessionId}/cancel`, { reason }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Cancel this session" description="Candidates and invigilators are notified. This cannot be undone."
      footer={<><Button variant="secondary" onClick={onClose}>Keep session</Button><Button variant="danger" loading={m.isPending} disabled={reason.trim().length < 5} onClick={() => m.mutate()}>Cancel session</Button></>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      <Field label="Reason" required>{(f) => <Textarea {...f} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
    </Dialog>
  );
}
