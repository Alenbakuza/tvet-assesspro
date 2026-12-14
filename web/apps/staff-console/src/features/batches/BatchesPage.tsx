import { get, post } from "@assess/api-client";
import { Alert, Badge, Button, Checkbox, Dialog, EmptyState, Field, Input, PageHeader, ProgressBar, Select, Skeleton, useToast } from "@assess/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardCheck, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { message } from "../../lib/errors";
import { useStaff } from "../../lib/refs";
import { Status } from "../../lib/ui";
import type { AssessmentRow } from "../assessments/AssessmentsPage";

export interface BatchRow {
  id: string; name: string; status: string; second_marking_pct: number; created_at: string; assessment_id: string; assessment_name: string; subject_code: string;
  subject_name: string; scripts: number; first_done: number; seconds: number; second_done: number; open_discrepancies: number;
}

/** M-04: marking batches. Allocation, progress, double marking and discrepancies, per assessment. */
export function BatchesPage() {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["batches"], queryFn: () => get<BatchRow[]>("/marking-batches") });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Marking batches" subtitle="Scripts are allocated anonymously. A share is double-marked; big differences become discrepancies to resolve."
        actions={<Button icon={<Plus aria-hidden className="size-4" />} onClick={() => setOpen(true)}>Open a batch</Button>} />
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <Alert tone="danger">{message(q.error)}</Alert> : !q.data.length ? (
        <EmptyState icon={<ClipboardCheck aria-hidden className="size-8" />} title="No marking batches">Open a batch once a session has closed and scripts are in.</EmptyState>
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {q.data.map((b) => (
            <li key={b.id}>
              <Link to={`/batches/${b.id}`} className="flex h-full flex-col gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)] transition hover:border-border-strong hover:shadow-[var(--shadow-raised)]">
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1"><p className="text-xs font-semibold uppercase tracking-wider text-primary">{b.subject_code} · {b.name}</p><p className="font-semibold">{b.assessment_name}</p></div>
                  <Status value={b.status} />
                </div>
                <ProgressBar value={(b.first_done / Math.max(1, b.scripts)) * 100} label={`First marking: ${b.first_done} of ${b.scripts} scripts`} />
                {b.seconds > 0 && <ProgressBar value={(b.second_done / b.seconds) * 100} label={`Second marking: ${b.second_done} of ${b.seconds}`} />}
                <div className="flex flex-wrap gap-2 text-sm">
                  <Badge>{b.second_marking_pct}% double-marked</Badge>
                  {b.open_discrepancies > 0 ? <Badge tone="warning">{b.open_discrepancies} open discrepanc{b.open_discrepancies === 1 ? "y" : "ies"}</Badge> : <Badge tone="success">No open discrepancies</Badge>}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {open && <OpenBatch onClose={() => setOpen(false)} onDone={(id) => nav(`/batches/${id}`)} />}
    </div>
  );
}

function OpenBatch({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const assessments = useQuery({ queryKey: ["assessments", "written"], queryFn: () => get<AssessmentRow[]>("/assessments", { status: "written" }) });
  const [aid, setAid] = useState("");
  const a = assessments.data?.find((x) => x.id === aid);
  const markers = useStaff("marker", a?.subject_id);
  const [ids, setIds] = useState<string[]>([]);
  const [pct, setPct] = useState("10");
  const m = useMutation({
    mutationFn: () => post<{ id: string }>(`/assessments/${aid}/marking-batches`, { marker_ids: ids, second_marking_pct: Number(pct) }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["batches"] }); toast("Batch opened and scripts allocated"); onDone(r.id); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Open a marking batch" description="Scripts are shuffled and shared evenly between the markers you choose. No marker sees candidate names."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!aid || !ids.length} onClick={() => m.mutate()}>Open batch</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Assessment" hint="Only assessments that have been written and are not yet in marking.">
          {(f) => <Select {...f} value={aid} onChange={(e) => { setAid(e.target.value); setIds([]); }}><option value="">Choose…</option>{assessments.data?.map((x) => <option key={x.id} value={x.id}>{x.subject_code} · {x.name}</option>)}</Select>}
        </Field>
        {assessments.isSuccess && !assessments.data.length && <Alert tone="info">No written assessments are waiting for marking.</Alert>}
        {aid && <fieldset><legend className="mb-2 text-sm font-medium">Markers</legend><div className="flex flex-col gap-2">{markers.data?.map((s) => <Checkbox key={s.id} label={s.full_name} checked={ids.includes(s.id)} onChange={() => setIds(ids.includes(s.id) ? ids.filter((x) => x !== s.id) : [...ids, s.id])} />)}</div></fieldset>}
        <Field label="Share of scripts to double-mark (%)">{(f) => <Input {...f} inputMode="numeric" value={pct} onChange={(e) => setPct(e.target.value.replace(/\D/g, ""))} />}</Field>
      </div>
    </Dialog>
  );
}
