import { get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Dialog, EmptyState, Field, Input, PageHeader, Select, Skeleton, Textarea, useToast } from "@assess/ui";
import { formatDate, human, relative } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Accessibility, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { message } from "../../lib/errors";
import { Status } from "../../lib/ui";

interface Accommodation {
  id: string; student_id: string; student_no: string; student_name: string; kind: string; value: Record<string, number>; valid_from: string; valid_to: string | null;
  status: string; source: string; notes: string | null; evidence_file_id: string | null; decision_reason: string | null; decided_at: string | null; created_at: string;
  decided_by: string | null; evidence_name: string | null; effect: { label: string } & Record<string, unknown>;
}

export const KINDS: Record<string, string> = {
  extra_time: "Extra time", rest_breaks: "Rest breaks", reader: "Reader", scribe: "Scribe", large_font: "Large font", high_contrast: "High contrast",
  screen_reader: "Screen reader", separate_venue: "Separate venue", other: "Other",
};

/** S-01 accommodation register and S-02 decisions. Approved accommodations apply to every future session automatically. */
export function AccommodationsPage() {
  const toast = useToast();
  const [status, setStatus] = useState("pending");
  const [q, setQ] = useState("");
  const [deciding, setDeciding] = useState<Accommodation | null>(null);
  const [adding, setAdding] = useState(false);
  const list = useQuery({ queryKey: ["accommodations", status, q], queryFn: () => get<Accommodation[]>("/accommodations", { status: status || undefined, q: q || undefined }) });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Accommodations" subtitle="Approved arrangements are applied to the student's exam sessions: extra time on the clock, font size in the exam client, and support staff on the seating plan."
        actions={<Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setAdding(true)}>Record an accommodation</Button>} />
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" className="flex gap-1 rounded-lg bg-surface-muted p-1">
          {[["pending", "Requests"], ["active", "Active"], ["rejected", "Declined"], ["expired", "Expired"], ["", "All"]].map(([k, l]) => (
            <button key={k} role="tab" aria-selected={status === k} onClick={() => setStatus(k!)} className={`min-h-9 rounded-md px-3.5 text-sm font-medium ${status === k ? "bg-surface shadow-[var(--shadow-card)]" : "text-muted hover:text-text"}`}>{l}</button>
          ))}
        </div>
        <label className="relative ml-auto w-full max-w-xs"><span className="sr-only">Search students</span>
          <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
          <Input className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or student number" /></label>
      </div>
      {list.isPending ? <Skeleton className="h-40" /> : !list.data?.length ? <EmptyState icon={<Accessibility aria-hidden className="size-8" />} title={status === "pending" ? "No requests waiting" : "Nothing here"}>Students request accommodations from the student app; you can also record them here.</EmptyState> : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {list.data.map((a) => (
            <li key={a.id} className="flex flex-col gap-3 rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)]">
              <div className="flex items-start gap-3">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-info-soft text-info"><Accessibility aria-hidden className="size-5" /></span>
                <div className="min-w-0 flex-1"><p className="font-semibold">{a.student_name}</p><p className="text-sm text-muted">{a.student_no} · {a.source === "student_request" ? `requested ${relative(a.created_at)}` : "recorded by staff"}</p></div>
                <Status value={a.status} />
              </div>
              <div className="flex flex-wrap items-center gap-2"><Badge tone="info">{a.effect.label || KINDS[a.kind]}</Badge><span className="text-sm text-muted">from {formatDate(a.valid_from)}{a.valid_to ? ` to ${formatDate(a.valid_to)}` : ", no end date"}</span></div>
              {a.notes && <p className="line-clamp-3 rounded-lg bg-surface-muted/60 p-3 text-sm">{a.notes}</p>}
              {a.decided_by && <p className="text-xs text-subtle">{a.status === "rejected" ? "Declined" : "Approved"} by {a.decided_by}{a.decided_at ? ` on ${formatDate(a.decided_at)}` : ""}{a.decision_reason ? `: ${a.decision_reason}` : ""}</p>}
              <div className="mt-auto flex gap-2">
                {a.status === "pending" && <Button size="sm" onClick={() => setDeciding(a)}>Decide</Button>}
                {a.status === "active" && <ExpireButton a={a} onDone={() => toast("Accommodation ended")} />}
              </div>
            </li>
          ))}
        </ul>
      )}
      {deciding && <DecideDialog a={deciding} onClose={() => setDeciding(null)} onDone={(ok) => { setDeciding(null); toast(ok ? "Approved and applied to upcoming sessions" : "Request declined"); }} />}
      {adding && <AddDialog onClose={() => setAdding(false)} onDone={() => { setAdding(false); toast("Accommodation recorded"); }} />}
    </div>
  );
}

function ValueInput({ kind, value, onChange }: { kind: string; value: Record<string, number>; onChange: (v: Record<string, number>) => void }) {
  if (kind === "extra_time") return <Field label="Extra time (%)" hint="Usually 25%.">{(f) => <Input {...f} inputMode="numeric" value={value.pct ?? 25} onChange={(e) => onChange({ pct: Number(e.target.value.replace(/\D/g, "")) })} />}</Field>;
  if (kind === "rest_breaks") return <Field label="Break minutes per hour">{(f) => <Input {...f} inputMode="numeric" value={value.minutes ?? 10} onChange={(e) => onChange({ minutes: Number(e.target.value.replace(/\D/g, "")) })} />}</Field>;
  if (kind === "large_font") return <Field label="Font scale">{(f) => <Select {...f} value={value.scale ?? 1.5} onChange={(e) => onChange({ scale: Number(e.target.value) })}>{[1.25, 1.5, 1.75, 2, 2.5].map((s) => <option key={s} value={s}>{s}×</option>)}</Select>}</Field>;
  return null;
}

function DecideDialog({ a, onClose, onDone }: { a: Accommodation; onClose: () => void; onDone: (approved: boolean) => void }) {
  const qc = useQueryClient();
  const [value, setValue] = useState<Record<string, number>>(a.value);
  const [reason, setReason] = useState("");
  const [validTo, setValidTo] = useState(a.valid_to ?? "");
  const m = useMutation({
    mutationFn: (approve: boolean) => post(`/accommodations/${a.id}/decide`, { approve, reason: reason || null, value, valid_to: validTo || null }),
    onSuccess: (_, ok) => { void qc.invalidateQueries({ queryKey: ["accommodations"] }); void qc.invalidateQueries({ queryKey: ["home"] }); onDone(ok); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`${KINDS[a.kind]} for ${a.student_name}`} description="The student is told the outcome. Declining needs a reason they can understand."
      footer={<><Button variant="secondary" loading={m.isPending && m.variables === false} disabled={reason.trim().length < 5} onClick={() => m.mutate(false)}>Decline</Button><Button loading={m.isPending && m.variables === true} onClick={() => m.mutate(true)}>Approve</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        {a.notes && <p className="rounded-lg bg-surface-muted p-3 text-sm">“{a.notes}”</p>}
        {a.evidence_name && <p className="text-sm">Evidence: {a.evidence_name}</p>}
        <ValueInput kind={a.kind} value={value} onChange={setValue} />
        <Field label="Valid until" hint="Leave empty for the rest of the programme.">{(f) => <Input {...f} type="date" value={validTo} onChange={(e) => setValidTo(e.target.value)} />}</Field>
        <Field label="Reason or note">{(f) => <Textarea {...f} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}

function ExpireButton({ a, onDone }: { a: Accommodation; onDone: () => void }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: () => put(`/accommodations/${a.id}`, { status: "expired" }), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["accommodations"] }); onDone(); } });
  return <Button size="sm" variant="ghost" loading={m.isPending} onClick={() => m.mutate()}>End now</Button>;
}

function AddDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 250); return () => clearTimeout(t); }, [q]);
  const students = useQuery({ queryKey: ["ref", "students", debounced], queryFn: () => get<Array<{ id: string; student_no: string; name: string; campus: string }>>("/reference/students", { q: debounced }), enabled: debounced.length >= 2 });
  const [student, setStudent] = useState<{ id: string; name: string } | null>(null);
  const [kind, setKind] = useState("extra_time");
  const [value, setValue] = useState<Record<string, number>>({});
  const [from, setFrom] = useState(new Date().toISOString().slice(0, 10));
  const [notes, setNotes] = useState("");
  const m = useMutation({
    mutationFn: () => post("/accommodations", { student_id: student!.id, kind, value, valid_from: from, notes: notes || null }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["accommodations"] }); onDone(); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Record an accommodation" description="Recorded accommodations are active straight away."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!student} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        {student ? <p className="flex items-center justify-between rounded-lg bg-primary-soft px-3 py-2 text-sm font-medium">{student.name}<button className="text-primary underline" onClick={() => setStudent(null)}>Change</button></p> : (
          <Field label="Student">{(f) => <>
            <Input {...f} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a name or student number" />
            {!!students.data?.length && <ul className="mt-1 max-h-40 overflow-y-auto rounded-lg border border-border">{students.data.map((s) => <li key={s.id}><button className="w-full px-3 py-2 text-left text-sm hover:bg-surface-muted" onClick={() => setStudent(s)}>{s.name} · {s.student_no} · {s.campus}</button></li>)}</ul>}
          </>}</Field>
        )}
        <Field label="Kind">{(f) => <Select {...f} value={kind} onChange={(e) => { setKind(e.target.value); setValue({}); }}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
        <ValueInput kind={kind} value={value} onChange={setValue} />
        <Field label="Valid from">{(f) => <Input {...f} type="date" value={from} onChange={(e) => setFrom(e.target.value)} />}</Field>
        <Field label="Notes" hint="Do not record diagnoses here; note only what was seen as evidence.">{(f) => <Textarea {...f} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}

export const kindLabel = (k: string) => KINDS[k] ?? human(k);
