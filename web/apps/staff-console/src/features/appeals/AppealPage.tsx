import { get, post } from "@assess/api-client";
import { Alert, Badge, Button, Card, DescriptionList, Dialog, Field, Input, PageHeader, SectionCard, Select, Textarea, Timeline, useToast } from "@assess/ui";
import { formatDateTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Gavel, PenLine, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { message } from "../../lib/errors";
import { useStaff } from "../../lib/refs";
import { QueryView, Status } from "../../lib/ui";
import type { AppealRow } from "./AppealsPage";

interface Appeal extends AppealRow {
  events: Array<{ event: string; at: string; detail: Record<string, unknown> | null; actor: string | null }>;
  previous_markers: Array<{ id: string; full_name: string; role: string }>;
  remark: { id: string; status: string; full_name: string } | null;
  allowed_actions: string[];
}

/** R-07: one appeal, from triage through an independent re-mark to a decision. */
export function AppealPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["appeals", id], queryFn: () => get<Appeal>(`/appeals/${id}`) });
  return <QueryView query={q}>{(a) => <View a={a} />}</QueryView>;
}

function View({ a }: { a: Appeal }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [dialog, setDialog] = useState<null | "accept" | "reject" | "remark" | "decide">(null);
  const done = (msg: string) => { void qc.invalidateQueries({ queryKey: ["appeals"] }); void qc.invalidateQueries({ queryKey: ["home"] }); setDialog(null); toast(msg); };
  const review = useMutation({ mutationFn: () => post(`/appeals/${a.id}/review`), onSuccess: () => done("Ready for a decision") });
  const close = useMutation({ mutationFn: () => post(`/appeals/${a.id}/close`), onSuccess: () => done("Appeal closed") });
  const can = (x: string) => a.allowed_actions.includes(x);
  const err = review.error ?? close.error;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/appeals" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Appeals</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{human(a.kind)} {a.reference}<Status value={a.outcome ?? a.status} /></span>}
        subtitle={`${a.student_name} · ${a.student_no} · ${a.assessment_name}`}
        actions={<>
          {can("reject") && <Button variant="secondary" icon={<ThumbsDown aria-hidden className="size-4" />} onClick={() => setDialog("reject")}>Reject</Button>}
          {can("accept") && <Button icon={<ThumbsUp aria-hidden className="size-4" />} onClick={() => setDialog("accept")}>Accept</Button>}
          {can("assign_remark") && <Button icon={<PenLine aria-hidden className="size-4" />} onClick={() => setDialog("remark")}>Assign re-mark</Button>}
          {can("review") && <Button variant="secondary" loading={review.isPending} onClick={() => review.mutate()}>Resolve without re-mark</Button>}
          {can("remark_received") && a.remark?.status === "done" && <Button loading={review.isPending} onClick={() => review.mutate()}>Take re-mark</Button>}
          {can("decide") && <Button icon={<Gavel aria-hidden className="size-4" />} onClick={() => setDialog("decide")}>Decide</Button>}
          {can("close") && <Button variant="secondary" loading={close.isPending} onClick={() => close.mutate()}>Close</Button>}
        </>}
      />
      {err && <Alert tone="danger">{message(err)}</Alert>}
      {a.status === "remarking" && a.remark && <Alert tone="info" title={`With ${a.remark.full_name} for re-marking`}>{a.remark.status === "done" ? "The re-mark is in. Take it to move to a decision." : "The re-marker sees the script without the earlier marks or comments."}</Alert>}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex flex-col gap-5">
          <Card className="p-5">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">The student's reasons</p>
            <p className="whitespace-pre-wrap text-[15px] leading-relaxed">{a.reason}</p>
            {a.evidence_file_ids.length > 0 && <p className="mt-3 text-sm text-muted">{a.evidence_file_ids.length} attachment(s)</p>}
          </Card>
          <div className="grid grid-cols-3 gap-3">
            {[["Original", a.previous_marks], ["Re-mark", a.remark_marks], ["Final", a.final_marks]].map(([l, v]) => (
              <Card key={l} className="p-4 text-center"><p className="text-sm text-muted">{l}</p><p className="mt-1 text-3xl font-semibold tabular-nums">{v !== null ? num(v) : "—"}</p><p className="text-xs text-subtle">of {num(a.total_marks, 0)}</p></Card>
            ))}
          </div>
          {a.decision_note && <Card className="p-5"><p className="mb-1 text-xs font-semibold uppercase tracking-wider text-subtle">Decision{a.decided_by ? ` by ${a.decided_by}` : ""}</p><p>{a.decision_note}</p></Card>}
        </div>
        <aside className="flex flex-col gap-5">
          <Card className="p-5"><DescriptionList items={[
            ["Result", `${num(a.raw_marks)} marks · ${num(a.percentage, 1)}% · symbol ${a.symbol}`],
            ["Script", <span key="s" className="font-mono">{a.script_code}</span>],
            ["Marked by", a.previous_markers.map((m) => `${m.full_name} (${m.role})`).join(", ") || "—"],
            ["Submitted", formatDateTime(a.submitted_at)],
          ]} /></Card>
          <SectionCard title="History"><Timeline items={a.events.map((e) => ({ title: `${human(e.event)}${e.actor ? ` · ${e.actor}` : ""}`, meta: formatDateTime(e.at), done: true }))} /></SectionCard>
        </aside>
      </div>
      {(dialog === "accept" || dialog === "reject") && <TriageDialog a={a} accept={dialog === "accept"} onClose={() => setDialog(null)} onDone={() => done(dialog === "accept" ? "Appeal accepted" : "Appeal rejected")} />}
      {dialog === "remark" && <RemarkDialog a={a} onClose={() => setDialog(null)} onDone={() => done("Re-mark assigned")} />}
      {dialog === "decide" && <DecideDialog a={a} onClose={() => setDialog(null)} onDone={() => done("Decision recorded; the student is notified")} />}
    </div>
  );
}

function TriageDialog({ a, accept, onClose, onDone }: { a: Appeal; accept: boolean; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const m = useMutation({ mutationFn: () => post(`/appeals/${a.id}/triage`, { accept, reason: reason || null }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={accept ? "Accept this appeal" : "Reject this appeal"} description={accept ? "It goes for review or an independent re-mark." : "The student is told why. Give a reason they can understand."}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={accept ? "primary" : "danger"} loading={m.isPending} disabled={!accept && reason.trim().length < 10} onClick={() => m.mutate()}>{accept ? "Accept" : "Reject"}</Button></>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      <Field label="Reason" required={!accept}>{(f) => <Textarea {...f} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
    </Dialog>
  );
}

function RemarkDialog({ a, onClose, onDone }: { a: Appeal; onClose: () => void; onDone: () => void }) {
  const markers = useStaff("marker");
  const exclude = new Set(a.previous_markers.map((m) => m.id));
  const [who, setWho] = useState("");
  const m = useMutation({ mutationFn: () => post(`/appeals/${a.id}/assign-remark`, { marker_id: who }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Assign an independent re-mark" description="Markers who already marked this script are left out."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!who} onClick={() => m.mutate()}>Assign</Button></>}>
      {m.isError && <div className="mb-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
      <Field label="Re-marker">{(f) => <Select {...f} value={who} onChange={(e) => setWho(e.target.value)}><option value="">Choose…</option>{markers.data?.filter((s) => !exclude.has(s.id)).map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</Select>}</Field>
    </Dialog>
  );
}

function DecideDialog({ a, onClose, onDone }: { a: Appeal; onClose: () => void; onDone: () => void }) {
  const [marks, setMarks] = useState(String(Number(a.remark_marks ?? a.previous_marks)));
  const [note, setNote] = useState("");
  const m = useMutation({ mutationFn: () => post(`/appeals/${a.id}/decision`, { final_marks: marks, note }), onSuccess: onDone });
  const diff = Number(marks) - Number(a.previous_marks);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Decide the appeal" description="A changed mark creates a result correction that a second person approves before the student system is updated."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={note.trim().length < 10 || marks === ""} onClick={() => m.mutate()}>Record decision</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label={`Final marks (out of ${num(a.total_marks, 0)})`} hint={`Original ${num(a.previous_marks)}${a.remark_marks ? `, re-mark ${num(a.remark_marks)}` : ""}`}>
          {(f) => <div className="flex items-center gap-3"><Input {...f} inputMode="decimal" className="w-28" value={marks} onChange={(e) => setMarks(e.target.value)} />{marks !== "" && <Badge tone={diff > 0 ? "success" : diff < 0 ? "danger" : "neutral"}>{diff > 0 ? "+" : ""}{num(diff)}</Badge>}</div>}
        </Field>
        <Field label="Reasons for the student" required>{(f) => <Textarea {...f} rows={4} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}
