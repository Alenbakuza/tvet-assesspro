import { get, post } from "@assess/api-client";
import { Alert, Avatar, Badge, Button, Card, Dialog, EmptyState, Field, Input, PageHeader, ProgressBar, SectionCard, Select, Textarea, useToast } from "@assess/ui";
import { cx, formatDuration, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookCheck, Scale, Users } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { message } from "../../lib/errors";
import { useStaff } from "../../lib/refs";
import { QueryView, Status } from "../../lib/ui";

interface Batch {
  id: string; name: string; status: string; seed: number; second_marking_pct: number; discrepancy_threshold: string;
  assessment: { id: string; name: string; status: string; total_marks: string };
  markers: Array<{ marker_id: string; full_name: string; role: string; total: number; done: number; in_progress: number; avg_sec: number | string | null }>;
  discrepancies: { open: number; resolved: number }; reviews: Array<{ id: string; status: string; decision: string | null; moderator_name?: string; is_external?: boolean }>;
}
interface Discrepancy {
  id: string; paper_item_id: string; first_mark: string; second_mark: string; status: string; final_mark: string | null; resolution_note: string | null;
  position: number; max_marks: string; resolved_by: string | null; third_assignment_id: string | null; third_marker: string | null; script_code: string;
}

/** M-05 progress, M-06 discrepancies and M-07 moderation sample for one batch. */
export function BatchPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["batches", id], queryFn: () => get<Batch>(`/marking-batches/${id}`), refetchInterval: 30_000 });
  return <QueryView query={q}>{(b) => <View b={b} />}</QueryView>;
}

function View({ b }: { b: Batch }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [sample, setSample] = useState(false);
  const total = b.markers.reduce((s, m) => s + m.total, 0);
  const done = b.markers.reduce((s, m) => s + m.done, 0);
  const disc = useQuery({ queryKey: ["batches", b.id, "discrepancies"], queryFn: () => get<Discrepancy[]>(`/marking-batches/${b.id}/discrepancies`) });
  const [resolving, setResolving] = useState<Discrepancy | null>(null);
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/batches" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Marking batches</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{b.name}<Status value={b.status} /></span>}
        subtitle={`${b.assessment.name} · out of ${num(b.assessment.total_marks, 0)} · ${b.second_marking_pct}% double-marked · discrepancy over ${num(b.discrepancy_threshold, 0)}% of an item's marks`}
        actions={<>
          {b.assessment.status !== "released" && <Button variant="secondary" icon={<BookCheck aria-hidden className="size-4" />} onClick={() => setSample(true)}>Send sample to moderation</Button>}
          <Link to={`/results/${b.assessment.id}`} className="inline-flex min-h-10 items-center rounded-[var(--radius-control)] bg-primary px-4 text-sm font-medium text-on-primary hover:bg-primary-hover">Results</Link>
        </>}
      />
      <div className="grid gap-3 sm:grid-cols-3">
        <Card className="p-4"><p className="text-sm text-muted">Scripts marked</p><p className="mt-1 text-2xl font-semibold tabular-nums">{done} <span className="text-base text-muted">/ {total}</span></p><div className="mt-2"><ProgressBar value={(done / Math.max(1, total)) * 100} label="Marking progress" /></div></Card>
        <Card className="p-4"><p className="text-sm text-muted">Open discrepancies</p><p className={cx("mt-1 text-2xl font-semibold tabular-nums", b.discrepancies.open > 0 && "text-warning")}>{b.discrepancies.open}</p><p className="text-xs text-subtle">{b.discrepancies.resolved} resolved</p></Card>
        <Card className="p-4"><p className="text-sm text-muted">Moderation</p><div className="mt-2 flex flex-wrap gap-1.5">{b.reviews.length ? b.reviews.map((r) => <Status key={r.id} value={r.decision ?? r.status} />) : <span className="text-sm text-subtle">Not sampled yet</span>}</div></Card>
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <SectionCard title="Markers" icon={Users}>
          <ul className="flex flex-col gap-4">
            {b.markers.map((m) => (
              <li key={`${m.marker_id}-${m.role}`} className="flex items-center gap-3">
                <Avatar name={m.full_name} />
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-sm font-medium">{m.full_name}{m.role !== "first" && <Badge tone="info">{m.role}</Badge>}</p>
                  <div className="mt-1"><ProgressBar value={(m.done / Math.max(1, m.total)) * 100} label={`${m.done} of ${m.total} done${m.in_progress ? `, ${m.in_progress} open` : ""}`} /></div>
                </div>
                <span className="w-20 text-right text-xs text-muted">{Number(m.avg_sec) > 0 ? `${formatDuration(Number(m.avg_sec))} per script` : ""}</span>
              </li>
            ))}
          </ul>
        </SectionCard>
        <SectionCard title="Discrepancies" icon={Scale}>
          {!disc.data?.length ? <EmptyState title="No discrepancies">When first and second marks differ by more than the threshold, the item appears here.</EmptyState> : (
            <ul className="flex flex-col gap-2">
              {disc.data.map((d) => (
                <li key={d.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium"><span className="font-mono">{d.script_code}</span> · Q{d.position}</span>
                    <span className="block text-sm text-muted">First {num(d.first_mark)} · second {num(d.second_mark)} · out of {num(d.max_marks, 0)}{d.third_marker ? ` · third marker ${d.third_marker}` : ""}</span>
                    {d.resolution_note && <span className="mt-1 block text-xs text-subtle">{d.resolved_by}: {d.resolution_note}</span>}
                  </span>
                  {d.status === "resolved" ? <Badge tone="success">Final {num(d.final_mark)}</Badge> : <Button size="sm" onClick={() => setResolving(d)}>Resolve</Button>}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
      {resolving && <ResolveDialog d={resolving} onClose={() => setResolving(null)} onDone={() => { setResolving(null); void qc.invalidateQueries({ queryKey: ["batches"] }); toast("Discrepancy resolved"); }} />}
      {sample && <SampleDialog batchId={b.id} onClose={() => setSample(false)} onDone={() => { setSample(false); void qc.invalidateQueries({ queryKey: ["batches"] }); toast("Sample sent to the moderator"); }} />}
    </div>
  );
}

function ResolveDialog({ d, onClose, onDone }: { d: Discrepancy; onClose: () => void; onDone: () => void }) {
  const [mode, setMode] = useState<"first" | "second" | "own" | "third">("first");
  const [mark, setMark] = useState("");
  const [note, setNote] = useState("");
  const [third, setThird] = useState("");
  const markers = useStaff("marker");
  const m = useMutation({
    mutationFn: () => mode === "third" ? post(`/discrepancies/${d.id}/assign-third`, { marker_id: third })
      : post(`/discrepancies/${d.id}/resolve`, { use: mode === "own" ? null : mode, final_mark: mode === "own" ? mark : null, note }),
    onSuccess: onDone,
  });
  const opts: Array<[typeof mode, string]> = [["first", `Keep first mark (${num(d.first_mark)})`], ["second", `Keep second mark (${num(d.second_mark)})`], ["own", "Set a final mark"], ["third", "Ask a third marker"]];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Resolve ${d.script_code} · Q${d.position}`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={mode === "third" ? !third : note.trim().length < 5 || (mode === "own" && !mark)} onClick={() => m.mutate()}>{mode === "third" ? "Assign" : "Resolve"}</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <div className="grid gap-2 sm:grid-cols-2">{opts.map(([k, l]) => <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)} className={cx("min-h-12 rounded-lg border-2 px-3 text-left text-sm font-medium", mode === k ? "border-primary bg-primary-soft" : "border-border")}>{l}</button>)}</div>
        {mode === "own" && <Field label={`Final mark (out of ${num(d.max_marks, 0)})`}>{(f) => <Input {...f} inputMode="decimal" value={mark} onChange={(e) => setMark(e.target.value)} />}</Field>}
        {mode === "third" ? <Field label="Third marker">{(f) => <Select {...f} value={third} onChange={(e) => setThird(e.target.value)}><option value="">Choose…</option>{markers.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</Select>}</Field>
          : <Field label="Reason" required hint="Recorded with the result and shown if the candidate appeals.">{(f) => <Textarea {...f} rows={3} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>}
      </div>
    </Dialog>
  );
}

function SampleDialog({ batchId, onClose, onDone }: { batchId: string; onClose: () => void; onDone: () => void }) {
  const mods = useStaff("moderator");
  const ext = useStaff("external_moderator");
  const [who, setWho] = useState("");
  const m = useMutation({ mutationFn: () => post(`/marking-batches/${batchId}/moderation-sample`, { moderator_id: who, external: !!ext.data?.some((x) => x.id === who) }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Send a sample to moderation" description="The sample takes the highest, the lowest, the borderline and a random tenth of scripts, at least five."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!who} onClick={() => m.mutate()}>Send sample</Button></>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      <Field label="Moderator">{(f) => <Select {...f} value={who} onChange={(e) => setWho(e.target.value)}><option value="">Choose…</option>
        {mods.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}{ext.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name} (external)</option>)}</Select>}</Field>
    </Dialog>
  );
}
