import { get, post } from "@assess/api-client";
import { Alert, Badge, Button, Card, DescriptionList, Dialog, EmptyState, Field, PageHeader, SectionCard, Textarea, Timeline, useToast } from "@assess/ui";
import { formatDate, formatDateTime, human, num, pct } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowLeft, BarChart3, CheckCircle2, FileText, History, MessageSquareText, Pencil, Send, Sparkles, Undo2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { message } from "../../lib/errors";
import { QueryView, Status } from "../../lib/ui";
import { ItemPreview, type PreviewOption, type RubricView } from "./ItemPreview";
import { TYPE_LABEL } from "./ItemsPage";

export interface ItemDetail {
  id: string; item_type: string; topic: string; outcome_code: string | null; cognitive_level: string; status: string; review_flag: string | null;
  author_id: string; author_name: string; subject_id: string; row_version: number; tags: string[];
  current: {
    id: string; version: number; stem_html: string; marks: string; difficulty_est: string | null; time_est_sec: number | null; language: string;
    key: Record<string, unknown> | null; explanation: string | null; provenance: string; keywords: string[]; rubric_id: string | null;
    approved_at: string | null; ai_meta: Record<string, unknown> | null; ai_confirmed: boolean; options: PreviewOption[];
  };
  versions: Array<{ id: string; version: number; created_at: string; approved_at: string | null; provenance: string }>;
  reviews: Array<{ id: string; stage: string; decision: string; comment: string | null; at: string; reviewer_name: string; version: number }>;
  stats: Array<{ id: string; assessment_name: string; n: number; facility: string; discrimination: string; omit_rate: string; mean_time_sec: number | null }>;
  usage: Array<{ paper_id: string; paper: string; status: string; version: number; exam_on: string | null }>;
  rubric: RubricView | null;
  missing: Array<{ field: string; message: string }> | string[];
  can: { update: boolean; submit: boolean; review: boolean; approve: boolean; retire: boolean };
}

const DECISION: Record<string, { label: string; tone: "success" | "warning" | "info" }> = {
  approved: { label: "Approved", tone: "success" }, changes_requested: { label: "Changes requested", tone: "warning" }, comment: { label: "Comment", tone: "info" },
};

/** A-03 item detail and A-04 review: the item as candidates see it, its key, history, review trail and statistics. */
export function ItemDetailPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["items", id], queryFn: () => get<ItemDetail>(`/items/${id}`) });
  return <QueryView query={q}>{(it) => <Detail it={it} />}</QueryView>;
}

function Detail({ it }: { it: ItemDetail }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [review, setReview] = useState<null | "comment" | "changes_requested" | "approved">(null);
  const [retire, setRetire] = useState(false);
  const [text, setText] = useState("");
  const done = (msg: string) => { void qc.invalidateQueries({ queryKey: ["items"] }); void qc.invalidateQueries({ queryKey: ["home"] }); toast(msg); setReview(null); setRetire(false); setText(""); };
  const submit = useMutation({ mutationFn: () => post(`/items/${it.id}/submit`), onSuccess: () => done("Sent for review") });
  const decide = useMutation({
    mutationFn: () => post(`/items/${it.id}/review`, { decision: review, comment: text || null, confirm_ai: it.current.provenance === "ai_draft" }),
    onSuccess: () => done(review === "approved" ? "Item approved" : review === "changes_requested" ? "Returned to the author" : "Comment added"),
  });
  const doRetire = useMutation({ mutationFn: () => post(`/items/${it.id}/retire`, { reason: text }), onSuccess: () => done("Item retired") });
  const c = it.current;
  const missing = (it.missing as Array<string | { message: string }>).map((m) => (typeof m === "string" ? m : m.message));
  const lastChange = it.reviews.find((r) => r.decision === "changes_requested" && r.version === c.version);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/items" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Item bank</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{it.topic}<Status value={it.status} /></span>}
        subtitle={`${TYPE_LABEL[it.item_type]} · ${num(c.marks)} marks · version ${c.version} · by ${it.author_name}`}
        actions={<>
          {it.can.retire && it.status !== "retired" && <Button variant="ghost" icon={<Archive aria-hidden className="size-4" />} onClick={() => setRetire(true)}>Retire</Button>}
          {it.can.update && it.status !== "retired" && <Button variant="secondary" icon={<Pencil aria-hidden className="size-4" />} onClick={() => nav(`/items/${it.id}/edit`)}>{["approved", "in_use"].includes(it.status) ? "New version" : "Edit"}</Button>}
          {it.can.submit && it.status === "draft" && <Button icon={<Send aria-hidden className="size-4" />} loading={submit.isPending} onClick={() => submit.mutate()}>Submit for review</Button>}
          {it.can.review && it.status === "in_review" && <>
            <Button variant="secondary" icon={<Undo2 aria-hidden className="size-4" />} onClick={() => setReview("changes_requested")}>Request changes</Button>
            <Button icon={<CheckCircle2 aria-hidden className="size-4" />} onClick={() => setReview("approved")}>Approve</Button>
          </>}
        </>}
      />
      {submit.isError && <Alert tone="danger" title="Not sent for review">{message(submit.error)}</Alert>}
      {lastChange && it.status === "draft" && (
        <Alert tone="warning" title={`${lastChange.reviewer_name} asked for changes`}>{lastChange.comment}</Alert>
      )}
      {missing.length > 0 && it.status === "draft" && (
        <Alert tone="info" title="Before this item can be submitted">
          <ul className="list-disc pl-5">{missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </Alert>
      )}
      {c.provenance === "ai_draft" && (
        <Alert tone="info" title="Drafted with AI assistance">
          A person must check the content and key before approval. Reviewers confirm this when they approve.
        </Alert>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex flex-col gap-5">
          <Card className="p-5">
            <ItemPreview itemType={it.item_type} stemHtml={c.stem_html} options={c.options} keyData={c.key} explanation={c.explanation} rubric={it.rubric} marks={c.marks} />
          </Card>

          <SectionCard title="Performance" icon={BarChart3}>
            {it.stats.length === 0 ? (
              <EmptyState title="Not used in a marked paper yet">Facility and discrimination appear after the first paper with this item is marked.</EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-left text-sm">
                  <thead className="text-xs uppercase tracking-wider text-subtle"><tr><th className="py-2 pr-3 font-semibold">Assessment</th><th className="py-2 pr-3 text-right font-semibold">Candidates</th><th className="py-2 pr-3 text-right font-semibold">Facility</th><th className="py-2 pr-3 text-right font-semibold">Discrimination</th><th className="py-2 pr-3 text-right font-semibold">Omitted</th><th className="py-2 text-right font-semibold">Mean time</th></tr></thead>
                  <tbody>
                    {it.stats.map((s) => {
                      const disc = Number(s.discrimination);
                      return (
                        <tr key={s.id} className="border-t border-border">
                          <td className="py-2 pr-3">{s.assessment_name}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">{s.n}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">{num(s.facility)}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">
                            <span className={disc < 0.2 ? "font-semibold text-warning" : ""}>{num(s.discrimination)}</span>
                            {disc < 0.2 && <span className="sr-only"> (weak)</span>}
                          </td>
                          <td className="py-2 pr-3 text-right tabular-nums">{pct(Number(s.omit_rate) * 100, 0)}</td>
                          <td className="py-2 text-right tabular-nums">{s.mean_time_sec ? `${Math.round(s.mean_time_sec / 60)} min` : "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                <p className="mt-2 text-xs text-muted">Facility is the share of marks earned. Discrimination below 0.20 suggests the item does not separate stronger and weaker candidates.</p>
              </div>
            )}
          </SectionCard>
        </div>

        <aside className="flex flex-col gap-5">
          <Card className="p-5">
            <DescriptionList items={[
              ["Outcome", it.outcome_code ?? "—"],
              ["Cognitive level", human(it.cognitive_level)],
              ["Difficulty", c.difficulty_est ? `${Math.round(Number(c.difficulty_est) * 100)}% expected correct` : "—"],
              ["Time", c.time_est_sec ? `${Math.round(c.time_est_sec / 60)} min ${c.time_est_sec % 60 ? `${c.time_est_sec % 60} s` : ""}` : "—"],
              ["Keywords", c.keywords.length ? <span className="flex flex-wrap gap-1">{c.keywords.map((k) => <Badge key={k}>{k}</Badge>)}</span> : "—"],
              ["Approved", c.approved_at ? formatDate(c.approved_at) : "Not yet"],
              ["Source", c.provenance === "ai_draft" ? <span className="inline-flex items-center gap-1"><Sparkles aria-hidden className="size-3.5" />AI draft{c.ai_confirmed ? ", checked" : ""}</span> : "Written by staff"],
            ]} />
          </Card>

          <SectionCard title="Review trail" icon={MessageSquareText} action={it.can.review ? <Button size="sm" variant="ghost" onClick={() => setReview("comment")}>Comment</Button> : undefined}>
            {it.reviews.length === 0 ? <p className="text-sm text-muted">No reviews yet.</p> : (
              <ul className="flex flex-col gap-3">
                {it.reviews.map((r) => (
                  <li key={r.id} className="rounded-lg border border-border p-3">
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-medium">{r.reviewer_name}</span>
                      <Badge tone={DECISION[r.decision]?.tone ?? "info"}>{DECISION[r.decision]?.label ?? human(r.decision)}</Badge>
                      <span className="ml-auto text-xs text-subtle">v{r.version} · {formatDate(r.at)}</span>
                    </div>
                    {r.comment && <p className="mt-1.5 text-sm text-muted">{r.comment}</p>}
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          <SectionCard title="Versions" icon={History}>
            <Timeline items={it.versions.map((v) => ({
              title: `Version ${v.version}${v.version === c.version ? " (current)" : ""}`,
              meta: `${formatDateTime(v.created_at)}${v.approved_at ? ` · approved ${formatDate(v.approved_at)}` : ""}`,
              done: !!v.approved_at, current: v.version === c.version,
            }))} />
          </SectionCard>

          <SectionCard title="Used in papers" icon={FileText}>
            {it.usage.length === 0 ? <p className="text-sm text-muted">Not on any paper yet.</p> : (
              <ul className="flex flex-col gap-1">
                {it.usage.map((u) => (
                  <li key={u.paper_id}>
                    <Link to={`/papers/${u.paper_id}`} className="flex min-h-11 items-center gap-2 rounded-md px-2 hover:bg-surface-muted">
                      <span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{u.paper}</span><span className="text-xs text-muted">v{u.version}{u.exam_on ? ` · ${formatDate(u.exam_on)}` : ""}</span></span>
                      <Status value={u.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
        </aside>
      </div>

      <Dialog open={!!review} onOpenChange={(o) => !o && setReview(null)}
        title={review === "approved" ? "Approve this item" : review === "changes_requested" ? "Request changes" : "Add a comment"}
        description={review === "approved" ? "Approved items can be placed on papers. The author is told." : review === "changes_requested" ? "The item goes back to the author as a draft with your comment." : "The author sees your comment. The status does not change."}
        footer={<>
          <Button variant="secondary" onClick={() => setReview(null)}>Cancel</Button>
          <Button loading={decide.isPending} disabled={review !== "approved" && text.trim().length < 3} onClick={() => decide.mutate()}>
            {review === "approved" ? "Approve" : review === "changes_requested" ? "Return to author" : "Add comment"}
          </Button>
        </>}>
        {decide.isError && <div className="mb-3"><Alert tone="danger">{message(decide.error)}</Alert></div>}
        {review === "approved" && c.provenance === "ai_draft" && <div className="mb-3"><Alert tone="info">By approving you confirm you have checked this AI-drafted content and its key.</Alert></div>}
        <Field label={review === "approved" ? "Comment (optional)" : "Comment"} required={review !== "approved"}>
          {(f) => <Textarea {...f} rows={4} value={text} onChange={(e) => setText(e.target.value)} maxLength={4000} />}
        </Field>
      </Dialog>

      <Dialog open={retire} onOpenChange={setRetire} title="Retire this item"
        description="Retired items cannot be added to new papers. Papers that already use it are not changed."
        footer={<><Button variant="secondary" onClick={() => setRetire(false)}>Cancel</Button><Button variant="danger" loading={doRetire.isPending} disabled={text.trim().length < 5} onClick={() => doRetire.mutate()}>Retire item</Button></>}>
        {doRetire.isError && <div className="mb-3"><Alert tone="danger">{message(doRetire.error)}</Alert></div>}
        <Field label="Reason" required hint="For example: exposed in a past paper, or outdated content.">
          {(f) => <Textarea {...f} rows={3} value={text} onChange={(e) => setText(e.target.value)} />}
        </Field>
      </Dialog>
    </div>
  );
}
