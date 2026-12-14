import { get, post } from "@assess/api-client";
import { Alert, Badge, Button, Dialog, EmptyState, Field, PageHeader, SectionCard, Select, Skeleton, Textarea, useToast } from "@assess/ui";
import { formatDate, human, num, relative } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ChevronRight, Copy, FolderOpen, ScanSearch } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { message } from "../../lib/errors";
import { Status } from "../../lib/ui";
import type { AssessmentRow } from "../assessments/AssessmentsPage";

interface CaseRow { id: string; reference: string; title: string; source: string; status: string; outcome: string | null; marks_hold: boolean; created_at: string; hearing_at: string | null; student_no: string | null; student_name: string | null; assessment_name: string | null; subject_code: string | null; owner: string | null }
interface Report { id: string; attempt_id: string; other_attempt_id: string | null; score_pct: string; status: string; created_at: string; provider: string; position: number | null; assessment_name: string; subject_code: string; script_a: string; script_b: string | null }
interface Anomaly { id: string; attempt_id: string; rule: string; score: string; reasons: string[] | Record<string, unknown>; outcome: string | null; created_at: string; student_no: string; student_name: string; assessment_name: string; subject_code: string }

/** S-05 integrity cases and S-07 detection: similarity reports and attempt anomalies to triage. */
export function IntegrityPage() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [tab, setTab] = useState<"cases" | "similarity" | "anomalies">("cases");
  const [running, setRunning] = useState(false);
  const cases = useQuery({ queryKey: ["integrity", "cases"], queryFn: () => get<CaseRow[]>("/integrity/cases") });
  const reports = useQuery({ queryKey: ["integrity", "reports"], queryFn: () => get<Report[]>("/similarity/reports"), enabled: tab === "similarity" });
  const anomalies = useQuery({ queryKey: ["integrity", "anomalies"], queryFn: () => get<Anomaly[]>("/integrity/anomalies", { open_only: false }), enabled: tab === "anomalies" });
  const dismiss = useMutation({ mutationFn: (id: string) => post(`/similarity/reports/${id}/dismiss`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ["integrity"] }); toast("Report dismissed"); } });
  const openCase = useMutation({
    mutationFn: (r: Report) => post<{ id: string }>("/integrity/cases", { source: "similarity", title: `Similar answers to Q${r.position ?? ""} (${num(r.score_pct, 0)}%)`, attempt_id: r.attempt_id, similarity_report_id: r.id, marks_hold: true }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["integrity"] }); nav(`/integrity/${r.id}`); },
  });
  const review = useMutation({ mutationFn: ({ id, outcome }: { id: string; outcome: string }) => post(`/integrity/anomalies/${id}/review`, { outcome }), onSuccess: () => void qc.invalidateQueries({ queryKey: ["integrity"] }) });
  const err = dismiss.error ?? openCase.error ?? review.error;
  const open = cases.data?.filter((c) => !c.outcome) ?? [];
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Academic integrity" subtitle="Flags are signals, not findings. A person reviews each one; marks are held while a case is open."
        actions={<Button variant="secondary" icon={<ScanSearch aria-hidden className="size-4" />} onClick={() => setRunning(true)}>Run similarity check</Button>} />
      <div role="tablist" className="flex w-fit gap-1 rounded-lg bg-surface-muted p-1">
        {([["cases", `Cases (${open.length} open)`], ["similarity", "Similarity"], ["anomalies", "Anomalies"]] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`min-h-9 rounded-md px-4 text-sm font-medium ${tab === k ? "bg-surface shadow-[var(--shadow-card)]" : "text-muted hover:text-text"}`}>{l}</button>
        ))}
      </div>
      {err && <Alert tone="danger">{message(err)}</Alert>}
      {tab === "cases" && (cases.isPending ? <Skeleton className="h-40" /> : !cases.data?.length ? <EmptyState icon={<FolderOpen aria-hidden className="size-8" />} title="No cases">Cases are opened from incidents, similarity reports, anomalies or a marker's flag.</EmptyState> : (
        <ul className="flex flex-col gap-2">
          {cases.data.map((c) => (
            <li key={c.id}>
              <Link to={`/integrity/${c.id}`} className="group flex flex-wrap items-center gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] hover:border-border-strong">
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2 text-xs text-subtle"><span className="font-mono">{c.reference}</span>· {human(c.source)} · {relative(c.created_at)}</span>
                  <span className="mt-0.5 block font-medium">{c.title}</span>
                  <span className="text-sm text-muted">{c.student_name ? `${c.student_name} · ${c.student_no}` : "No student linked"}{c.subject_code ? ` · ${c.subject_code}` : ""}{c.owner ? ` · ${c.owner}` : ""}</span>
                </span>
                {c.marks_hold && <Badge tone="warning">Marks held</Badge>}
                {c.hearing_at && <Badge tone="info">Hearing {formatDate(c.hearing_at)}</Badge>}
                <Status value={c.outcome ?? c.status} />
                <ChevronRight aria-hidden className="size-4 text-subtle group-hover:text-text" />
              </Link>
            </li>
          ))}
        </ul>
      ))}
      {tab === "similarity" && (
        <SectionCard title="Similarity reports" icon={Copy}>
          {!reports.data?.length ? <p className="text-sm text-muted">No reports. Run a check on a written assessment; pairs above the threshold appear here.</p> : (
            <ul className="flex flex-col gap-2">
              {reports.data.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
                  <span className="grid size-14 shrink-0 place-items-center rounded-lg bg-danger-soft text-lg font-semibold tabular-nums text-danger">{num(r.score_pct, 0)}%</span>
                  <span className="min-w-0 flex-1 text-sm"><span className="block font-medium">{r.subject_code} · Q{r.position} · <span className="font-mono">{r.script_a}</span> and <span className="font-mono">{r.script_b}</span></span><span className="text-muted">{r.assessment_name} · {human(r.provider)}</span></span>
                  <Status value={r.status} />
                  {r.status === "open" && <><Button size="sm" variant="ghost" onClick={() => dismiss.mutate(r.id)}>Dismiss</Button><Button size="sm" loading={openCase.isPending} onClick={() => openCase.mutate(r)}>Open case</Button></>}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      )}
      {tab === "anomalies" && (
        <SectionCard title="Attempt anomalies" icon={Activity}>
          {!anomalies.data?.length ? <p className="text-sm text-muted">No anomalies scored. The scorer looks at answer timing, focus loss and re-connections after a session closes.</p> : (
            <ul className="flex flex-col gap-2">
              {anomalies.data.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3 text-sm">
                  <span className="min-w-0 flex-1"><span className="block font-medium">{a.student_name} · {a.subject_code}</span><span className="text-muted">{human(a.rule)} · score {num(a.score, 2)} · {(Array.isArray(a.reasons) ? a.reasons : Object.keys(a.reasons)).join("; ")}</span></span>
                  {a.outcome ? <Status value={a.outcome} /> : <><Button size="sm" variant="ghost" onClick={() => review.mutate({ id: a.id, outcome: "dismissed" })}>Dismiss</Button><Button size="sm" onClick={() => review.mutate({ id: a.id, outcome: "incident" })}>Raise incident</Button></>}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      )}
      {running && <RunCheck onClose={() => setRunning(false)} onDone={(n) => { setRunning(false); setTab("similarity"); void qc.invalidateQueries({ queryKey: ["integrity"] }); toast(`${n} pair(s) flagged`); }} />}
    </div>
  );
}

function RunCheck({ onClose, onDone }: { onClose: () => void; onDone: (flagged: number) => void }) {
  const assessments = useQuery({ queryKey: ["assessments", ""], queryFn: () => get<AssessmentRow[]>("/assessments") });
  const [aid, setAid] = useState("");
  const [why, setWhy] = useState("");
  const m = useMutation({ mutationFn: () => post<{ pairs_compared: number; flagged: number; threshold_pct: number }>("/similarity/checks", { assessment_id: aid }), onSuccess: (r) => onDone(r.flagged) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Run a similarity check" description="Written answers are compared in pairs. Shared phrasing from the question or the memo is ignored, and short answers are skipped."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} disabled={!aid} onClick={() => m.mutate()}>Run check</Button></>}>
      <div className="flex flex-col gap-3">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Assessment">{(f) => <Select {...f} value={aid} onChange={(e) => setAid(e.target.value)}><option value="">Choose…</option>{assessments.data?.filter((a) => ["written", "marking", "approved", "released"].includes(a.status)).map((a) => <option key={a.id} value={a.id}>{a.subject_code} · {a.name}</option>)}</Select>}</Field>
        <Field label="Note (optional)">{(f) => <Textarea {...f} rows={2} value={why} onChange={(e) => setWhy(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}
