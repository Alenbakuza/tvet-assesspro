import { get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, DescriptionList, Dialog, Field, Input, PageHeader, SectionCard, Select, Textarea, Timeline, useToast } from "@assess/ui";
import { formatDateTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Gavel, MessageSquareQuote } from "lucide-react";
import { Fragment, useState } from "react";
import { Link, useParams } from "react-router";
import { message } from "../../lib/errors";
import { QueryView, Status } from "../../lib/ui";

interface Case {
  id: string; reference: string; title: string; summary: string | null; source: string; status: string; outcome: string | null; sanction: string | null;
  marks_hold: boolean; created_at: string; hearing_at: string | null; decided_at: string | null; student_no: string | null; student_name: string | null;
  assessment_name: string | null; owner: string | null; script_code: string | null; row_version: number;
  statements: Array<{ at: string; by: string; text: string; party: string }> | null;
  timeline: Array<{ event: string; at: string; detail: Record<string, unknown> | null }>;
  incidents: Array<{ id: string; category: string; description: string; created_at: string; recorded_by: string }>;
  similarity: Array<{ id: string; score_pct: string; spans: { a: number[][]; b: number[][] }; provider: string; status: string; position: number; text_a: string; text_b: string }>;
  anomalies: Array<{ id: string; rule: string; score: string; reasons: unknown; outcome: string | null }>;
  files: Array<{ id: string; filename: string; content_type: string; size_bytes: number }>;
}

/** S-06: one integrity case. Evidence side by side, statements, a hearing, and a recorded outcome. */
export function CasePage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["integrity", "case", id], queryFn: () => get<Case>(`/integrity/cases/${id}`) });
  return <QueryView query={q}>{(c) => <View c={c} />}</QueryView>;
}

/** Mark the matching spans of a text so the officer sees exactly what was shared. */
function Highlighted({ text, spans }: { text: string; spans: number[][] }) {
  const sorted = [...spans].sort((a, b) => a[0]! - b[0]!);
  const parts: Array<{ t: string; hit: boolean }> = [];
  let at = 0;
  for (const [s, e] of sorted) {
    if (s! > at) parts.push({ t: text.slice(at, s), hit: false });
    parts.push({ t: text.slice(Math.max(at, s!), e), hit: true });
    at = Math.max(at, e!);
  }
  if (at < text.length) parts.push({ t: text.slice(at), hit: false });
  return <p className="whitespace-pre-wrap text-[15px] leading-relaxed">{parts.map((p, i) => <Fragment key={i}>{p.hit ? <mark className="rounded bg-danger-soft px-0.5 text-text">{p.t}</mark> : p.t}</Fragment>)}</p>;
}

function View({ c }: { c: Case }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [statement, setStatement] = useState("");
  const [party, setParty] = useState("officer");
  const [deciding, setDeciding] = useState(false);
  const [hearing, setHearing] = useState(c.hearing_at?.slice(0, 16) ?? "");
  const refresh = () => void qc.invalidateQueries({ queryKey: ["integrity"] });
  const upd = useMutation({ mutationFn: (body: Record<string, unknown>) => put(`/integrity/cases/${c.id}`, body, { ifMatch: c.row_version }), onSuccess: () => { refresh(); setStatement(""); toast("Case updated"); } });
  const closed = !!c.outcome;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/integrity" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Integrity</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{c.title}<Status value={c.outcome ?? c.status} /></span>}
        subtitle={`${c.reference} · from ${human(c.source)} · opened ${formatDateTime(c.created_at)}`}
        actions={!closed && <>
          {c.status === "open" && <Button variant="secondary" loading={upd.isPending} onClick={() => upd.mutate({ status: "investigating" })}>Start investigating</Button>}
          <Button icon={<Gavel aria-hidden className="size-4" />} onClick={() => setDeciding(true)}>Record outcome</Button>
        </>}
      />
      {upd.isError && <Alert tone="danger">{message(upd.error)}</Alert>}
      {c.marks_hold && !closed && <Alert tone="warning" title="This student's marks for the assessment are held">They are not released until the case has an outcome.</Alert>}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex min-w-0 flex-col gap-5">
          {c.summary && <Card className="p-5"><p className="mb-1 text-xs font-semibold uppercase tracking-wider text-subtle">Summary</p><p>{c.summary}</p></Card>}
          {c.similarity.map((s) => (
            <SectionCard key={s.id} title={`Question ${s.position} · ${num(s.score_pct, 0)}% shared`} action={<Badge>{human(s.provider)}</Badge>}>
              <div className="grid gap-4 lg:grid-cols-2">
                <div><p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">This candidate{c.script_code ? ` · ${c.script_code}` : ""}</p><div className="rounded-lg border border-border p-4"><Highlighted text={s.text_a} spans={s.spans.a} /></div></div>
                <div><p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">Other candidate</p><div className="rounded-lg border border-border p-4"><Highlighted text={s.text_b} spans={s.spans.b} /></div></div>
              </div>
              <p className="mt-3 text-xs text-subtle">Highlighted text appears in both answers. Wording from the question and phrasing common to many candidates is not counted.</p>
            </SectionCard>
          ))}
          {c.incidents.length > 0 && (
            <SectionCard title="Incidents in the room">
              <ul className="flex flex-col gap-2 text-sm">{c.incidents.map((i) => <li key={i.id} className="rounded-lg border border-border p-3"><Badge tone="warning">{human(i.category)}</Badge> <span className="text-xs text-subtle">{formatDateTime(i.created_at)} · {i.recorded_by}</span><p className="mt-1">{i.description}</p></li>)}</ul>
            </SectionCard>
          )}
          <SectionCard title="Statements" icon={MessageSquareQuote}>
            <ul className="flex flex-col gap-3">
              {(c.statements ?? []).map((s, i) => (
                <li key={i} className="rounded-lg bg-surface-muted/60 p-3"><p className="text-xs text-subtle">{human(s.party)} · {s.by} · {formatDateTime(s.at)}</p><p className="mt-1 whitespace-pre-wrap text-sm">{s.text}</p></li>
              ))}
              {!c.statements?.length && <li className="text-sm text-muted">No statements yet.</li>}
            </ul>
            {!closed && (
              <div className="mt-4 flex flex-col gap-2">
                <div className="flex gap-2"><Select aria-label="From" className="w-40" value={party} onChange={(e) => setParty(e.target.value)}>{["officer", "student", "witness", "invigilator"].map((p) => <option key={p} value={p}>{human(p)}</option>)}</Select></div>
                <Textarea aria-label="Statement" rows={3} value={statement} onChange={(e) => setStatement(e.target.value)} placeholder="Record what was said or found" />
                <div><Button size="sm" disabled={statement.trim().length < 5} loading={upd.isPending} onClick={() => upd.mutate({ statement, party })}>Add statement</Button></div>
              </div>
            )}
          </SectionCard>
        </div>
        <aside className="flex flex-col gap-5">
          <Card className="p-5"><DescriptionList items={[
            ["Student", c.student_name ? `${c.student_name} · ${c.student_no}` : "—"], ["Assessment", c.assessment_name ?? "—"], ["Owner", c.owner ?? "—"],
            ["Outcome", c.outcome ? `${human(c.outcome)}${c.sanction ? `: ${c.sanction}` : ""}` : "Open"],
          ]} /></Card>
          {!closed && (
            <SectionCard title="Hearing">
              <div className="flex flex-col gap-2">
                <Input type="datetime-local" aria-label="Hearing date and time" value={hearing} onChange={(e) => setHearing(e.target.value)} />
                <Button size="sm" variant="secondary" disabled={!hearing} onClick={() => upd.mutate({ status: "hearing", hearing_at: new Date(hearing).toISOString() })}>Schedule hearing</Button>
                <p className="text-xs text-subtle">The student is notified and may bring a representative.</p>
              </div>
            </SectionCard>
          )}
          <SectionCard title="Attempt log"><Timeline items={c.timeline.slice(0, 20).map((t) => ({ title: human(t.event), meta: `${formatDateTime(t.at)}${t.detail ? ` · ${Object.entries(t.detail).map(([k, v]) => `${k}: ${String(v)}`).join(", ")}` : ""}`, done: true }))} /></SectionCard>
        </aside>
      </div>
      {deciding && <OutcomeDialog c={c} onClose={() => setDeciding(false)} onDone={() => { setDeciding(false); refresh(); toast("Outcome recorded"); }} />}
    </div>
  );
}

function OutcomeDialog({ c, onClose, onDone }: { c: Case; onClose: () => void; onDone: () => void }) {
  const [outcome, setOutcome] = useState("no_case");
  const [sanction, setSanction] = useState("");
  const [penalty, setPenalty] = useState("");
  const m = useMutation({ mutationFn: () => post(`/integrity/cases/${c.id}/outcome`, { outcome, sanction: sanction || null, penalty_marks: outcome === "mark_penalty" ? Number(penalty) : null }), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Record the outcome" description="The held marks are released, with any penalty applied through a result correction."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={outcome === "mark_penalty" && !penalty} onClick={() => m.mutate()}>Record outcome</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Outcome">{(f) => <Select {...f} value={outcome} onChange={(e) => setOutcome(e.target.value)}>{[["no_case", "No case to answer"], ["warning", "Written warning"], ["mark_penalty", "Mark penalty"], ["zero", "Zero for the assessment"], ["referred", "Referred to the disciplinary committee"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
        {outcome === "mark_penalty" && <Field label="Marks deducted">{(f) => <Input {...f} inputMode="decimal" value={penalty} onChange={(e) => setPenalty(e.target.value)} />}</Field>}
        <Field label="Sanction or note">{(f) => <Textarea {...f} rows={3} value={sanction} onChange={(e) => setSanction(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}
