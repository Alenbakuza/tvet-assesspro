import { get, post, type Me } from "@assess/api-client";
import { Alert, Badge, Button, Dialog, EmptyState, Field, PageHeader, SectionCard, Skeleton, Textarea, useToast } from "@assess/ui";
import { formatDate, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, FileCheck2, PencilLine } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { auth, hasRole } from "../../lib/auth";
import { message } from "../../lib/errors";
import { Status } from "../../lib/ui";
import type { AssessmentRow } from "../assessments/AssessmentsPage";

interface Correction {
  id: string; student_no: string; name: string; assessment_name: string; subject_code: string; reason_code: string; note: string; status: string;
  previous: { raw_marks: string; symbol: string | null }; corrected: { raw_marks: string; symbol?: string | null }; requested_by: string; created_at: string;
}

/** R-01: assessments by results stage, and corrections waiting for a second approver. */
export function ResultsPage() {
  const me = auth((s) => s.me) as Me;
  const q = useQuery({ queryKey: ["assessments", ""], queryFn: () => get<AssessmentRow[]>("/assessments") });
  const corrections = useQuery({ queryKey: ["results", "corrections"], queryFn: () => get<Correction[]>("/result-corrections", { status: "pending" }) });
  const [deciding, setDeciding] = useState<Correction | null>(null);
  const stages = ["marking", "written", "approved", "released"];
  const rows = (q.data ?? []).filter((a) => stages.includes(a.status)).sort((a, b) => stages.indexOf(a.status) - stages.indexOf(b.status));
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Results" subtitle="Reconcile entries and marks, get two approvals, then release to students and the student system." />
      {!!corrections.data?.length && (
        <SectionCard title="Corrections waiting for approval" icon={PencilLine}>
          <ul className="flex flex-col gap-2">
            {corrections.data.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
                <span className="min-w-0 flex-1 text-sm"><span className="font-medium">{c.name} · {c.student_no}</span><span className="block text-muted">{c.assessment_name}: {num(c.previous.raw_marks)} → {num(c.corrected.raw_marks)} · {human(c.reason_code)} · by {c.requested_by}</span></span>
                <Button size="sm" onClick={() => setDeciding(c)}>Review</Button>
              </li>
            ))}
          </ul>
        </SectionCard>
      )}
      {q.isPending ? <Skeleton className="h-48" /> : !rows.length ? <EmptyState icon={<FileCheck2 aria-hidden className="size-8" />} title="Nothing to process">Assessments appear here once they are written.</EmptyState> : (
        <ul className="overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface shadow-[var(--shadow-card)]">
          {rows.map((a) => (
            <li key={a.id} className="border-t border-border first:border-0">
              <Link to={`/results/${a.id}`} className="group flex min-h-16 flex-wrap items-center gap-3 px-5 py-3 hover:bg-surface-muted/60">
                <span className="min-w-0 flex-1"><span className="block font-medium">{a.name}</span><span className="text-sm text-muted">{a.subject_code} · written {a.exam_on ? formatDate(a.exam_on) : "—"} · {num(a.weight_pct)}% of the final mark</span></span>
                <Status value={a.status} />
                <ChevronRight aria-hidden className="size-4 text-subtle group-hover:text-text" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {deciding && <CorrectionDecision c={deciding} canDecide={hasRole(me, "exam_officer", "hod")} onClose={() => setDeciding(null)} />}
    </div>
  );
}

export function CorrectionDecision({ c, canDecide, onClose }: { c: Correction; canDecide: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const m = useMutation({
    mutationFn: (approve: boolean) => post(`/result-corrections/${c.id}/decide`, { approve, note: note || null }),
    onSuccess: (_, approve) => { void qc.invalidateQueries({ queryKey: ["results"] }); toast(approve ? "Correction approved" : "Correction rejected"); onClose(); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Result correction" description="A second person must approve every change to a released result. The student is told and the student system is updated."
      footer={canDecide ? <><Button variant="secondary" onClick={() => m.mutate(false)} loading={m.isPending && m.variables === false}>Reject</Button><Button onClick={() => m.mutate(true)} loading={m.isPending && m.variables === true}>Approve</Button></> : <Button onClick={onClose}>Close</Button>}>
      <div className="flex flex-col gap-3 text-sm">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <p><span className="font-medium">{c.name}</span> ({c.student_no}) · {c.assessment_name}</p>
        <p className="text-2xl font-semibold tabular-nums">{num(c.previous.raw_marks)} <span className="text-muted">→</span> {num(c.corrected.raw_marks)}</p>
        <p><Badge>{human(c.reason_code)}</Badge> requested by {c.requested_by}</p>
        <p className="rounded-md bg-surface-muted p-2">{c.note}</p>
        {canDecide && <Field label="Note">{(f) => <Textarea {...f} rows={2} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>}
      </div>
    </Dialog>
  );
}
