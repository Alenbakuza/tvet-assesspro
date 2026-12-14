import { get, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, Dialog, Field, Input, PageHeader, SectionCard, Skeleton, Textarea, useToast } from "@assess/ui";
import { cx, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, MessageSquarePlus, Save, Undo2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { AnswerView } from "../../lib/answer";
import { message } from "../../lib/errors";
import { QueryView, Status } from "../../lib/ui";
import { ItemPreview, type PreviewOption } from "../items/ItemPreview";
import { TYPE_LABEL } from "../items/ItemsPage";

interface Review {
  id: string; target_type: "paper_version" | "marking_batch"; target_id: string; paper_id: string | null; status: string; decision: string | null;
  summary: string | null; is_external: boolean; checklist: Array<{ code: string; label: string; mandatory: boolean }>;
  answers: Array<{ check_code: string; answer: "yes" | "no" | "na" | null; comment: string | null }>; comments: Array<{ item_ref: string | null; comment: string }>;
}
interface PaperForReview {
  id: string; title: string; status: string; version: { version: number; content_hash: string; instructions_html: string | null } | null;
  items: Array<{ id: string; position: number; section: string | null; marks: string; item_type: string; topic: string; outcome_code: string | null; cognitive_level: string;
    stem_html: string; options: PreviewOption[]; key: Record<string, unknown> | null; explanation: string | null }>;
  version_coverage?: unknown;
}
interface Sample {
  review_id: string; batch: { id: string; name: string; status: string }; assessment: { name: string; total_marks: string; pass_mark_pct: string };
  samples: Array<{ id: string; attempt_id: string; script_code: string; reason: string; marker_total: string; moderator_mark: string | null; difference: string | null }>;
}
interface Script {
  script_code: string; total: string;
  items: Array<{ paper_item_id: string; position: number; stem_html: string; marks: string; item_type: string; options: PreviewOption[]; memo: { key: unknown; explanation: string | null };
    response: Record<string, unknown> | null; awarded: string | null; comment: string | null }>;
}
type Answers = Record<string, { answer: "yes" | "no" | "na" | null; comment: string }>;

/** A-12 paper moderation and M-08 marks moderation: a checklist, comments and a decision, for one task. */
export function ReviewPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["moderation", "review", id], queryFn: () => get<Review>(`/moderation-reviews/${id}`) });
  return <QueryView query={q}>{(r) => <View r={r} />}</QueryView>;
}

function View({ r }: { r: Review }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const toast = useToast();
  const readOnly = r.status === "completed";
  const [answers, setAnswers] = useState<Answers>(() => Object.fromEntries(r.checklist.map((c) => {
    const a = r.answers.find((x) => x.check_code === c.code);
    return [c.code, { answer: a?.answer ?? null, comment: a?.comment ?? "" }];
  })));
  const [comments, setComments] = useState(r.comments.map((c) => ({ item_ref: c.item_ref ?? "", comment: c.comment })));
  const [summary, setSummary] = useState(r.summary ?? "");
  const [finish, setFinish] = useState<null | "approved" | "changes_required">(null);
  const body = (decision: string | null) => ({
    answers: Object.entries(answers).map(([check_code, a]) => ({ check_code, answer: a.answer, comment: a.comment || null })),
    comments: comments.filter((c) => c.comment.trim()).map((c) => ({ item_ref: c.item_ref || null, comment: c.comment })),
    summary: summary || null, decision,
  });
  const save = useMutation({
    mutationFn: (decision: string | null) => put(`/moderation-reviews/${r.id}`, body(decision)),
    onSuccess: (_, decision) => {
      void qc.invalidateQueries({ queryKey: ["moderation"] }); void qc.invalidateQueries({ queryKey: ["papers"] }); void qc.invalidateQueries({ queryKey: ["home"] });
      if (decision) { toast(decision === "approved" ? "Moderation complete: approved" : "Returned with changes required"); nav("/moderation"); } else toast("Progress saved");
    },
  });
  const missing = r.checklist.filter((c) => c.mandatory && !answers[c.code]?.answer);
  const addComment = (ref: string) => setComments((c) => [...c, { item_ref: ref, comment: "" }]);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/moderation" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Moderation</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{r.target_type === "paper_version" ? "Paper moderation" : "Marks moderation"}<Status value={r.decision ?? r.status} />{r.is_external && <Badge tone="info">External</Badge>}</span>}
        actions={!readOnly && <>
          <Button variant="secondary" icon={<Save aria-hidden className="size-4" />} loading={save.isPending && save.variables === null} onClick={() => save.mutate(null)}>Save progress</Button>
          <Button variant="secondary" icon={<Undo2 aria-hidden className="size-4" />} onClick={() => setFinish("changes_required")}>Changes required</Button>
          <Button icon={<CheckCircle2 aria-hidden className="size-4" />} onClick={() => setFinish("approved")}>Approve</Button>
        </>}
      />
      {save.isError && <Alert tone="danger">{message(save.error)}</Alert>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0">
          {r.target_type === "paper_version" && r.paper_id ? <PaperBody paperId={r.paper_id} onComment={readOnly ? undefined : addComment} />
            : <SampleBody reviewId={r.id} readOnly={readOnly} />}
        </div>
        <aside className="flex flex-col gap-5 xl:sticky xl:top-20 xl:max-h-[calc(100vh-6rem)] xl:self-start xl:overflow-y-auto">
          <SectionCard title="Checklist">
            <ol className="flex flex-col gap-4">
              {r.checklist.map((c) => {
                const a = answers[c.code]!;
                return (
                  <li key={c.code}>
                    <p className="text-sm font-medium">{c.label}{c.mandatory && <span className="text-danger" aria-label="required"> *</span>}</p>
                    <div role="radiogroup" aria-label={c.label} className="mt-1.5 flex gap-1.5">
                      {(["yes", "no", "na"] as const).map((v) => (
                        <button key={v} type="button" role="radio" aria-checked={a.answer === v} disabled={readOnly}
                          onClick={() => setAnswers({ ...answers, [c.code]: { ...a, answer: v } })}
                          className={cx("min-h-9 flex-1 rounded-md border text-sm font-medium transition disabled:cursor-default",
                            a.answer === v ? (v === "yes" ? "border-success bg-success-soft text-success" : v === "no" ? "border-danger bg-danger-soft text-danger" : "border-border-strong bg-surface-muted") : "border-border hover:border-border-strong")}>
                          {v === "na" ? "N/A" : v === "yes" ? "Yes" : "No"}
                        </button>
                      ))}
                    </div>
                    {(a.answer === "no" || a.comment) && (
                      <Input className="mt-1.5 text-sm" aria-label={`Comment on ${c.label}`} placeholder="What needs to change?" value={a.comment} disabled={readOnly}
                        onChange={(e) => setAnswers({ ...answers, [c.code]: { ...a, comment: e.target.value } })} />
                    )}
                  </li>
                );
              })}
            </ol>
          </SectionCard>
          <SectionCard title="Comments" action={!readOnly ? <Button size="sm" variant="ghost" icon={<MessageSquarePlus aria-hidden className="size-4" />} onClick={() => addComment("")}>Add</Button> : undefined}>
            {comments.length === 0 ? <p className="text-sm text-muted">{readOnly ? "No comments." : "Comment on a question from its card, or add a general comment."}</p> : (
              <ul className="flex flex-col gap-3">
                {comments.map((c, i) => (
                  <li key={i} className="flex flex-col gap-1.5">
                    <Input aria-label="Question" className="h-8 w-24 text-sm" placeholder="Q no." value={c.item_ref} disabled={readOnly} onChange={(e) => setComments(comments.map((x, j) => (j === i ? { ...x, item_ref: e.target.value } : x)))} />
                    <Textarea aria-label="Comment" rows={2} value={c.comment} disabled={readOnly} onChange={(e) => setComments(comments.map((x, j) => (j === i ? { ...x, comment: e.target.value } : x)))} />
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
          <SectionCard title="Summary">
            <Textarea aria-label="Summary" rows={4} value={summary} disabled={readOnly} onChange={(e) => setSummary(e.target.value)} placeholder="Your overall finding, for the author and the head of department." />
          </SectionCard>
        </aside>
      </div>

      <Dialog open={!!finish} onOpenChange={(o) => !o && setFinish(null)}
        title={finish === "approved" ? "Approve and finish" : "Return with changes required"}
        description={finish === "approved" ? "Your review is locked once you finish." : "The author gets your checklist and comments. A new version will come back to you."}
        footer={<><Button variant="secondary" onClick={() => setFinish(null)}>Cancel</Button>
          <Button variant={finish === "approved" ? "primary" : "danger"} loading={save.isPending} disabled={missing.length > 0 || (finish === "changes_required" && !summary.trim() && !comments.some((c) => c.comment.trim()))} onClick={() => save.mutate(finish)}>
            {finish === "approved" ? "Approve" : "Return"}</Button></>}>
        {missing.length > 0 ? <Alert tone="warning" title="Answer every required check first">{missing.map((m) => m.label).join("; ")}</Alert>
          : finish === "changes_required" && !summary.trim() && !comments.some((c) => c.comment.trim()) ? <Alert tone="warning">Add a summary or at least one comment so the author knows what to change.</Alert>
          : <p className="text-sm text-muted">{Object.values(answers).filter((a) => a.answer === "no").length} check(s) answered No, {comments.filter((c) => c.comment.trim()).length} comment(s).</p>}
      </Dialog>
    </div>
  );
}

function PaperBody({ paperId, onComment }: { paperId: string; onComment?: (ref: string) => void }) {
  const q = useQuery({ queryKey: ["papers", paperId], queryFn: () => get<PaperForReview>(`/papers/${paperId}`) });
  if (!q.data) return q.isError ? <Alert tone="danger">{message(q.error)}</Alert> : <Skeleton className="h-96" />;
  const p = q.data;
  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-wrap items-center gap-3 p-4">
        <div className="min-w-0 flex-1"><p className="font-semibold">{p.title}</p><p className="text-sm text-muted">Version {p.version?.version} · {p.items.length} questions · {num(p.items.reduce((s, i) => s + Number(i.marks), 0), 0)} marks</p></div>
        <Link to={`/papers/${p.id}`} className="text-sm font-medium text-primary">Open paper page</Link>
      </Card>
      {p.items.map((it) => (
        <Card key={it.id} className="p-5">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">
            <Badge>{TYPE_LABEL[it.item_type]}</Badge><span>{it.topic} · {it.outcome_code} · {it.cognitive_level}</span>
            {onComment && <Button size="sm" variant="ghost" className="ml-auto" icon={<MessageSquarePlus aria-hidden className="size-4" />} onClick={() => onComment(`Q${it.position}`)}>Comment</Button>}
          </div>
          <ItemPreview number={it.position} itemType={it.item_type} stemHtml={it.stem_html} options={it.options} keyData={it.key} explanation={it.explanation} marks={it.marks} />
        </Card>
      ))}
    </div>
  );
}

function SampleBody({ reviewId, readOnly }: { reviewId: string; readOnly: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["moderation", "sample", reviewId], queryFn: () => get<Sample>(`/moderation-reviews/${reviewId}/sample`) });
  const [open, setOpen] = useState<string | null>(null);
  const [marks, setMarks] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: ({ id, mark }: { id: string; mark: string }) => put(`/moderation-reviews/${reviewId}/samples/${id}`, { moderator_mark: mark }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["moderation", "sample", reviewId] }),
  });
  if (!q.data) return q.isError ? <Alert tone="danger">{message(q.error)}</Alert> : <Skeleton className="h-64" />;
  const s = q.data;
  const done = s.samples.filter((x) => x.moderator_mark !== null).length;
  return (
    <div className="flex flex-col gap-4">
      <Card className="p-4">
        <p className="font-semibold">{s.assessment.name}</p>
        <p className="text-sm text-muted">{s.batch.name} · {s.samples.length} scripts in the sample · {done} re-marked · out of {num(s.assessment.total_marks, 0)}, pass at {num(s.assessment.pass_mark_pct, 0)}%</p>
      </Card>
      {save.isError && <Alert tone="danger">{message(save.error)}</Alert>}
      <div className="overflow-x-auto rounded-[var(--radius-card)] border border-border bg-surface">
        <table className="w-full min-w-[560px] text-left text-sm">
          <caption className="sr-only">Moderation sample</caption>
          <thead className="bg-surface-muted/60 text-xs uppercase tracking-wider text-subtle"><tr><th className="px-4 py-2.5 font-semibold">Script</th><th className="px-4 py-2.5 font-semibold">Why sampled</th><th className="px-4 py-2.5 text-right font-semibold">Marker</th><th className="px-4 py-2.5 text-right font-semibold">Your mark</th><th className="px-4 py-2.5 text-right font-semibold">Difference</th></tr></thead>
          <tbody>
            {s.samples.map((x) => {
              const diff = x.difference !== null ? Number(x.difference) : null;
              return (
                <tr key={x.id} className={cx("border-t border-border", open === x.attempt_id && "bg-primary-soft/40")}>
                  <td className="px-4 py-2"><button className="font-mono font-medium text-primary underline-offset-2 hover:underline" onClick={() => setOpen(open === x.attempt_id ? null : x.attempt_id)}>{x.script_code}</button></td>
                  <td className="px-4 py-2 capitalize">{x.reason}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{num(x.marker_total)}</td>
                  <td className="px-4 py-2 text-right">
                    {readOnly ? <span className="tabular-nums">{x.moderator_mark !== null ? num(x.moderator_mark) : "—"}</span> : (
                      <Input aria-label={`Your mark for ${x.script_code}`} inputMode="decimal" className="ml-auto h-9 w-20 text-right"
                        value={marks[x.id] ?? (x.moderator_mark !== null ? String(Number(x.moderator_mark)) : "")}
                        onChange={(e) => setMarks({ ...marks, [x.id]: e.target.value })}
                        onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== String(Number(x.moderator_mark))) save.mutate({ id: x.id, mark: v }); }} />
                    )}
                  </td>
                  <td className={cx("px-4 py-2 text-right tabular-nums", diff !== null && Math.abs(diff) >= 3 ? "font-semibold text-danger" : diff ? "text-warning" : "text-muted")}>{diff === null ? "—" : `${diff > 0 ? "+" : ""}${num(diff)}`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {open && <ScriptPanel reviewId={reviewId} attemptId={open} />}
    </div>
  );
}

function ScriptPanel({ reviewId, attemptId }: { reviewId: string; attemptId: string }) {
  const q = useQuery({ queryKey: ["moderation", "script", reviewId, attemptId], queryFn: () => get<Script>(`/moderation-reviews/${reviewId}/scripts/${attemptId}`) });
  if (!q.data) return <Skeleton className="h-64" />;
  const s = q.data;
  return (
    <SectionCard title={`Script ${s.script_code} · marker total ${num(s.total)}`}>
      <ol className="flex flex-col divide-y divide-border">
        {s.items.map((it) => (
          <li key={it.paper_item_id} className="grid gap-3 py-4 first:pt-0 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_80px]">
            <div className="min-w-0"><p className="mb-1 text-xs font-semibold text-subtle">Q{it.position} · {TYPE_LABEL[it.item_type]}</p><div className="rich text-sm" dangerouslySetInnerHTML={{ __html: it.stem_html }} /></div>
            <div className="min-w-0"><AnswerView itemType={it.item_type} answer={it.response} options={it.options} />{it.comment && <p className="mt-1 text-xs italic text-muted">Marker: {it.comment}</p>}</div>
            <p className="text-right text-sm tabular-nums"><span className="text-lg font-semibold">{it.awarded !== null ? num(it.awarded) : "—"}</span><span className="text-muted"> / {num(it.marks, 0)}</span></p>
          </li>
        ))}
      </ol>
    </SectionCard>
  );
}
