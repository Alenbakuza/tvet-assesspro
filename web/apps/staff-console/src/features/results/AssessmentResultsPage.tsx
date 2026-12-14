import { download, get, post, type Me } from "@assess/api-client";
import { Alert, Badge, BarChart, Button, Card, DataTable, Dialog, Field, Input, PageHeader, SectionCard, Select, Stat, Textarea, Timeline, useToast, type ColumnDef } from "@assess/ui";
import { formatDateTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Calculator, CheckCircle2, CircleAlert, FileSpreadsheet, Megaphone, RotateCw, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { auth, hasRole } from "../../lib/auth";
import { message } from "../../lib/errors";
import { Status } from "../../lib/ui";

interface Recon { entries: number; present: number; absent: number; submitted: number; marked: number; unmarked: number; batches_open: number; discrepancies_open: number; holds: number; not_batched: number; blocking: string[]; ok: boolean }
interface Result {
  id: string; student_id: string; student_no: string; name: string; raw_marks: string | null; percentage: string | null; symbol: string | null; status: string;
  hold_reason: string | null; released_at: string | null; components: { sections?: Record<string, string>; capped?: boolean; adjustment?: string } | null;
  correction: { status: string; new_raw: string } | null; appeal: { id: string; status: string } | null;
}
interface ResultsData {
  results: Result[];
  batch: null | { id: string; status: string; counts: { held: number; pass: number; absent: number; entries: number; symbols: Record<string, number>; mean_pct: number; with_marks: number; grade_scale: string; reconciliation: Recon };
    approved_hod_at: string | null; approved_exo_at: string | null; released_at: string | null; hod: string | null; exam_officer: string | null };
  exports: Array<{ id: string; kind: string; status: string; sent_at: string | null; ack_at: string | null; acknowledged_count: number | null; exceptions: unknown[]; attempts: number; error: string | null; rows: number }>;
}

/** R-02 reconciliation, R-03 approval, R-04 release and R-05 corrections for one assessment. */
export function AssessmentResultsPage() {
  const { id = "" } = useParams();
  const me = auth((s) => s.me) as Me;
  const qc = useQueryClient();
  const toast = useToast();
  const data = useQuery({ queryKey: ["results", id], queryFn: () => get<ResultsData>(`/assessments/${id}/results`) });
  const recon = useQuery({ queryKey: ["results", id, "recon"], queryFn: () => get<Recon>(`/assessments/${id}/results/reconciliation`) });
  const a = useQuery({ queryKey: ["assessments", id], queryFn: () => get<{ name: string; status: string; subject: { code: string } }>(`/assessments/${id}`) });
  const [correcting, setCorrecting] = useState<Result | null>(null);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["results"] }); void qc.invalidateQueries({ queryKey: ["assessments"] }); };
  const compute = useMutation({ mutationFn: () => post(`/assessments/${id}/results/compute`, { dry_run: false }), onSuccess: () => { refresh(); toast("Results calculated"); } });
  const approve = useMutation({ mutationFn: (bid: string) => post(`/result-batches/${bid}/approve`), onSuccess: () => { refresh(); toast("Approval recorded"); } });
  const release = useMutation({ mutationFn: (bid: string) => post(`/result-batches/${bid}/release`), onSuccess: () => { refresh(); toast("Results released to students and the student system"); } });
  const retry = useMutation({ mutationFn: (eid: string) => post(`/sis-exports/${eid}/retry`), onSuccess: () => { refresh(); toast("Export sent again"); } });
  const sheet = useMutation({ mutationFn: () => download(`/assessments/${id}/mark-sheet.xlsx`, `Mark sheet ${a.data?.subject.code ?? ""}.xlsx`) });
  const b = data.data?.batch;
  const r = recon.data;
  const err = compute.error ?? approve.error ?? release.error ?? retry.error ?? sheet.error;
  const isHod = hasRole(me, "hod");
  const isExo = hasRole(me, "exam_officer");

  const cols = useMemo<Array<ColumnDef<Result, any>>>(() => [
    { accessorKey: "student_no", header: "Student no." },
    { accessorKey: "name", header: "Name", cell: (c) => <span className="font-medium">{c.getValue()}</span> },
    { accessorKey: "raw_marks", header: "Marks", cell: (c) => <span className="tabular-nums">{c.getValue() !== null ? num(c.getValue()) : "—"}</span> },
    { accessorKey: "percentage", header: "%", sortingFn: (x, y) => Number(x.original.percentage ?? -1) - Number(y.original.percentage ?? -1), cell: (c) => <span className="tabular-nums">{c.getValue() !== null ? `${num(c.getValue(), 1)}%` : "—"}</span> },
    { accessorKey: "symbol", header: "Symbol", cell: (c) => c.getValue() ? <Badge tone={c.getValue() === "ABS" ? "danger" : Number(c.getValue()) >= 4 ? "success" : "warning"}>{c.getValue()}</Badge> : "—" },
    { accessorKey: "status", header: "Status", cell: (c) => <span className="flex flex-wrap gap-1"><Status value={c.row.original.status} />{c.row.original.hold_reason && <Badge tone="warning">{c.row.original.hold_reason}</Badge>}{c.row.original.appeal && <Badge tone="info">Appeal {human(c.row.original.appeal.status)}</Badge>}{c.row.original.correction && <Badge tone="warning">Correction {human(c.row.original.correction.status)}</Badge>}</span> },
  ], []);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/results" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Results</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{a.data?.name ?? "Results"}{a.data && <Status value={a.data.status} />}</span>}
        actions={<>
          <Button variant="secondary" icon={<FileSpreadsheet aria-hidden className="size-4" />} loading={sheet.isPending} onClick={() => sheet.mutate()}>Mark sheet</Button>
          {!b?.released_at && <Button variant="secondary" icon={<Calculator aria-hidden className="size-4" />} loading={compute.isPending} disabled={!r?.ok} onClick={() => compute.mutate()}>{b ? "Recalculate" : "Calculate results"}</Button>}
          {b && !b.released_at && isHod && !b.approved_hod_at && <Button icon={<ShieldCheck aria-hidden className="size-4" />} loading={approve.isPending} onClick={() => approve.mutate(b.id)}>Approve as HoD</Button>}
          {b && !b.released_at && isExo && b.approved_hod_at && !b.approved_exo_at && <Button icon={<ShieldCheck aria-hidden className="size-4" />} loading={approve.isPending} onClick={() => approve.mutate(b.id)}>Approve as exam officer</Button>}
          {b && !b.released_at && isExo && b.approved_hod_at && b.approved_exo_at && <Button icon={<Megaphone aria-hidden className="size-4" />} loading={release.isPending} onClick={() => release.mutate(b.id)}>Release results</Button>}
        </>}
      />
      {err && <Alert tone="danger">{message(err)}</Alert>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex min-w-0 flex-col gap-5">
          {b && (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Card className="p-4"><Stat label="Entries" value={b.counts.entries} hint={`${b.counts.absent} absent`} /></Card>
              <Card className="p-4"><Stat label="Pass rate" value={`${Math.round((b.counts.pass / Math.max(1, b.counts.with_marks)) * 100)}%`} hint={`${b.counts.pass} of ${b.counts.with_marks}`} tone="success" /></Card>
              <Card className="p-4"><Stat label="Mean" value={`${num(b.counts.mean_pct, 1)}%`} /></Card>
              <Card className="p-4"><Stat label="Held" value={b.counts.held} tone={b.counts.held ? "warning" : undefined} hint="Not released with the rest" /></Card>
            </div>
          )}
          {b && (
            <SectionCard title={`Symbols · ${b.counts.grade_scale}`}>
              <BarChart label="Candidates per symbol" data={Object.entries(b.counts.symbols).sort(([x], [y]) => (x === "ABS" ? 1 : y === "ABS" ? -1 : Number(y) - Number(x))).map(([k, v]) => ({ label: k, value: v, muted: k === "ABS" }))} />
            </SectionCard>
          )}
          <SectionCard title="Results">
            {!data.data?.results.length ? <p className="text-sm text-muted">Calculate results once reconciliation passes.</p>
              : <DataTable data={data.data.results} columns={cols} caption="Results per candidate" onRowClick={(row) => row.status === "released" && setCorrecting(row)} rowLabel={(row) => `${row.name}, open correction`} />}
            {b?.released_at && <p className="mt-2 text-xs text-subtle">Select a released result to request a correction. Corrections need a second approver.</p>}
          </SectionCard>
        </div>

        <aside className="flex flex-col gap-5">
          <SectionCard title="Reconciliation" action={r ? (r.ok ? <Badge tone="success">Ready</Badge> : <Badge tone="warning">Blocked</Badge>) : undefined}>
            {r && (
              <>
                <dl className="grid grid-cols-2 gap-2 text-sm">
                  {([["Entered", r.entries], ["Present", r.present], ["Absent", r.absent], ["Submitted", r.submitted], ["Fully marked", r.marked], ["Not marked", r.unmarked], ["Open discrepancies", r.discrepancies_open], ["Holds", r.holds]] as Array<[string, number]>).map(([l, v]) => (
                    <div key={l} className="rounded-md bg-surface-muted/60 px-2.5 py-1.5"><dt className="text-xs text-subtle">{l}</dt><dd className="font-semibold tabular-nums">{v}</dd></div>
                  ))}
                </dl>
                {r.blocking.length > 0 && <ul className="mt-3 flex flex-col gap-1.5 text-sm">{r.blocking.map((x) => <li key={x} className="flex gap-2"><CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />{x}</li>)}</ul>}
                {r.ok && <p className="mt-3 flex items-center gap-2 text-sm text-success"><CheckCircle2 aria-hidden className="size-4" />Every entry is accounted for.</p>}
              </>
            )}
          </SectionCard>
          {b && (
            <SectionCard title="Sign-off">
              <Timeline items={[
                { title: "Calculated", done: true },
                { title: b.approved_hod_at ? `Approved by ${b.hod}` : "Head of department approval", meta: b.approved_hod_at ? formatDateTime(b.approved_hod_at) : undefined, done: !!b.approved_hod_at, current: !b.approved_hod_at },
                { title: b.approved_exo_at ? `Approved by ${b.exam_officer}` : "Exam officer approval", meta: b.approved_exo_at ? formatDateTime(b.approved_exo_at) : undefined, done: !!b.approved_exo_at, current: !!b.approved_hod_at && !b.approved_exo_at },
                { title: b.released_at ? "Released" : "Release", meta: b.released_at ? formatDateTime(b.released_at) : "Students are notified; the student system receives the marks", done: !!b.released_at, current: !!b.approved_exo_at && !b.released_at },
              ]} />
            </SectionCard>
          )}
          {!!data.data?.exports.length && (
            <SectionCard title="Student system">
              <ul className="flex flex-col gap-2 text-sm">
                {data.data.exports.map((x) => (
                  <li key={x.id} className="rounded-lg border border-border p-3">
                    <p className="flex items-center gap-2"><Status value={x.status} /><span className="text-muted">{human(x.kind)} · {x.rows} rows</span></p>
                    <p className="mt-1 text-xs text-subtle">{x.ack_at ? `Acknowledged ${formatDateTime(x.ack_at)} (${x.acknowledged_count})` : x.sent_at ? `Sent ${formatDateTime(x.sent_at)}` : "Queued"} · attempt {x.attempts}</p>
                    {x.error && <p className="mt-1 text-xs text-danger">{x.error}</p>}
                    {x.status === "failed" && <Button size="sm" variant="secondary" className="mt-2" icon={<RotateCw aria-hidden className="size-4" />} loading={retry.isPending} onClick={() => retry.mutate(x.id)}>Retry</Button>}
                  </li>
                ))}
              </ul>
            </SectionCard>
          )}
        </aside>
      </div>
      {correcting && <CorrectionRequest r={correcting} onClose={() => setCorrecting(null)} onDone={() => { setCorrecting(null); refresh(); toast("Correction requested; a second approver must confirm it"); }} />}
    </div>
  );
}

function CorrectionRequest({ r, onClose, onDone }: { r: Result; onClose: () => void; onDone: () => void }) {
  const [raw, setRaw] = useState(r.raw_marks ? String(Number(r.raw_marks)) : "");
  const [code, setCode] = useState("marking_error");
  const [note, setNote] = useState("");
  const m = useMutation({ mutationFn: () => post(`/results/${r.id}/corrections`, { raw_marks: raw, reason_code: code, note }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Correct ${r.name}'s result`} description={`Currently ${num(r.raw_marks)} marks, symbol ${r.symbol}.`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={note.trim().length < 10 || !raw} onClick={() => m.mutate()}>Request correction</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Corrected raw marks">{(f) => <Input {...f} inputMode="decimal" value={raw} onChange={(e) => setRaw(e.target.value)} />}</Field>
        <Field label="Reason">{(f) => <Select {...f} value={code} onChange={(e) => setCode(e.target.value)}>{["marking_error", "transcription", "appeal", "moderation", "administrative"].map((c) => <option key={c} value={c}>{human(c)}</option>)}</Select>}</Field>
        <Field label="Explanation" required>{(f) => <Textarea {...f} rows={3} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}
