import { get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Checkbox, Input, Skeleton, Textarea, useToast } from "@assess/ui";
import { cx, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Bot, CheckCheck, ChevronLeft, ChevronRight, Flag, Keyboard, Save } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { AnswerView, wordCount } from "../../lib/answer";
import { message } from "../../lib/errors";
import { Html } from "../../lib/rich";
import { Status } from "../../lib/ui";
import { TYPE_LABEL } from "../items/ItemsPage";
import type { Assignment } from "./MarkingPage";

interface Criterion { id: string; criterion: string; weight: string; levels: Array<{ label: string; marks: number; descriptor?: string }> }
interface ScriptItem {
  paper_item_id: string; position: number; section: string | null; item_type: string; stem_html: string; marks: string;
  options: Array<{ label: string; body_html: string; is_correct?: boolean }>; set_title: string | null; set_stimulus: string | null;
  memo: { key: Record<string, unknown> | null; explanation: string | null }; auto_markable: boolean; rubric: Criterion[] | null;
  exemplars: Array<{ marks: string; answer_html: string; note: string | null }>;
  response: { answer: Record<string, unknown> | null; answer_text: string | null; flagged: boolean } | null; auto_mark: string | null;
  my_mark: { marks: string; rubric_levels: Array<{ criterion_id: string; level: string; marks: string }> | null; comment: string | null; flags: string[] } | null;
}
interface Script {
  assignment_id: string; script_code: string; role: string; status: string; assessment: { name: string; total_marks: string; ai_suggestions_enabled: boolean };
  batch: { id: string; name: string; status: string }; items: ScriptItem[];
}
interface Suggestion { status: string; levels: Array<{ criterion_id: string; criterion: string; level: string; marks: number }>; total: number; confidence: number; evidence: string[]; model: string }
interface Entry { marks: string; levels: Record<string, { level: string; marks: number }>; comment: string; flags: string[]; ai: Suggestion | null; dirty: boolean }

const FLAGS = [["blank", "Blank"], ["illegible", "Illegible"], ["needs_review", "Needs a second look"], ["suspected_misconduct", "Suspected misconduct"]] as const;

/** M-02 marking workbench and M-03 rubric marking: one anonymous script, question by question, keyboard friendly. */
export function WorkbenchPage() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["marking", "script", id], queryFn: () => get<Script>(`/marking/assignments/${id}/script`) });
  if (q.isPending) return <Skeleton className="h-[70vh]" />;
  if (q.isError) return <Alert tone="danger" title="This script could not be opened">{message(q.error)}</Alert>;
  return <Bench key={id} s={q.data} />;
}

function initial(it: ScriptItem): Entry {
  const m = it.my_mark;
  return {
    marks: m ? String(Number(m.marks)) : it.auto_markable && it.auto_mark !== null ? String(Number(it.auto_mark)) : "",
    levels: Object.fromEntries((m?.rubric_levels ?? []).map((l) => [l.criterion_id, { level: l.level, marks: Number(l.marks) }])),
    comment: m?.comment ?? "", flags: m?.flags ?? [], ai: null, dirty: false,
  };
}

function Bench({ s }: { s: Script }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const toast = useToast();
  const manual = s.items.filter((i) => !i.auto_markable);
  const [entries, setEntries] = useState<Record<string, Entry>>(() => Object.fromEntries(s.items.map((i) => [i.paper_item_id, initial(i)])));
  const [cur, setCur] = useState(() => Math.max(0, manual.findIndex((i) => !i.my_mark)));
  const [showObjective, setShowObjective] = useState(false);
  const list = showObjective ? s.items : manual;
  const item = list[Math.min(cur, list.length - 1)];
  const readOnly = s.status === "done";
  const assignments = useQuery({ queryKey: ["marking", "assignments"], queryFn: () => get<Assignment[]>("/marking/assignments") });
  const total = s.items.reduce((sum, i) => sum + (Number(entries[i.paper_item_id]?.marks) || 0), 0);
  const missing = manual.filter((i) => entries[i.paper_item_id]?.marks === "").length;

  const save = useMutation({
    mutationFn: (ids: string[]) => put(`/marking/assignments/${s.assignment_id}/marks`, {
      marks: ids.map((pid) => {
        const e = entries[pid]!;
        return {
          paper_item_id: pid, marks: e.marks === "" ? null : e.marks, comment: e.comment || null, flags: e.flags,
          rubric_levels: Object.keys(e.levels).length ? Object.entries(e.levels).map(([criterion_id, l]) => ({ criterion_id, level: l.level, marks: l.marks })) : null,
          ai_suggestion: e.ai ? { model: e.ai.model, total: e.ai.total, confidence: e.ai.confidence, accepted: Number(e.marks) === e.ai.total } : null,
        };
      }),
    }),
    onSuccess: (_, ids) => setEntries((p) => ({ ...p, ...Object.fromEntries(ids.map((i) => [i, { ...p[i]!, dirty: false }])) })),
  });
  const dirtyIds = Object.entries(entries).filter(([, e]) => e.dirty).map(([k]) => k);
  const flush = useCallback(() => { if (dirtyIds.length && !readOnly) save.mutate(dirtyIds); }, [dirtyIds.join(","), readOnly]); // eslint-disable-line react-hooks/exhaustive-deps
  const go = (i: number) => { flush(); setCur(Math.max(0, Math.min(list.length - 1, i))); };
  const complete = useMutation({
    mutationFn: async () => { if (dirtyIds.length) await save.mutateAsync(dirtyIds); return post(`/marking/assignments/${s.assignment_id}/complete`); },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["marking"] }); void qc.invalidateQueries({ queryKey: ["home"] });
      toast(`Script ${s.script_code} completed`);
      const next = assignments.data?.find((a) => a.id !== s.assignment_id && a.batch_id === s.batch.id && a.status !== "done");
      nav(next ? `/marking/${next.id}` : "/marking");
    },
  });

  // Autosave a few seconds after the last change, so a closed laptop loses nothing.
  useEffect(() => { if (!dirtyIds.length || readOnly) return; const t = setTimeout(flush, 2500); return () => clearTimeout(t); }, [entries]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).closest("input, textarea, select");
      if (e.altKey && e.key === "ArrowDown") { e.preventDefault(); go(cur + 1); }
      else if (e.altKey && e.key === "ArrowUp") { e.preventDefault(); go(cur - 1); }
      else if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); flush(); }
      else if (!typing && (e.key === "j" || e.key === "k")) go(cur + (e.key === "j" ? 1 : -1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!item) return <Alert tone="info">This script has no questions to mark by hand.</Alert>;
  const e = entries[item.paper_item_id]!;
  const upd = (o: Partial<Entry>) => setEntries((p) => ({ ...p, [item.paper_item_id]: { ...p[item.paper_item_id]!, ...o, dirty: true } }));
  const pickLevel = (c: Criterion, l: { label: string; marks: number }) => {
    const levels = { ...e.levels, [c.id]: { level: l.label, marks: l.marks } };
    const sum = Object.values(levels).reduce((a, x) => a + x.marks, 0);
    upd({ levels, marks: String(Math.min(sum, Number(item.marks))) });
  };

  return (
    <div className="-mx-4 -mt-4 flex min-h-[calc(100vh-4rem)] flex-col sm:-mx-6 lg:-mx-8">
      <div className="sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-border bg-surface/95 px-4 py-3 backdrop-blur sm:px-6 lg:px-8">
        <Link to="/marking" aria-label="Back to marking" className="grid size-9 place-items-center rounded-lg hover:bg-surface-muted"><ArrowLeft className="size-5" /></Link>
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-subtle">{s.assessment.name}</p>
          <p className="flex items-center gap-2 font-semibold">Script <span className="font-mono">{s.script_code}</span><Status value={s.status} />{s.role !== "first" && <Badge tone="info">{s.role} marker</Badge>}</p>
        </div>
        <div className="ml-auto flex items-center gap-4">
          <span className="text-right"><span className="block text-2xl font-semibold tabular-nums">{num(total, 1)}<span className="text-base text-muted"> / {num(s.assessment.total_marks, 0)}</span></span>
            <span className="block text-xs text-subtle" aria-live="polite">{save.isPending ? "Saving…" : dirtyIds.length ? "Unsaved changes" : "All changes saved"}</span></span>
          {!readOnly && <Button variant="secondary" icon={<Save aria-hidden className="size-4" />} disabled={!dirtyIds.length} onClick={flush}>Save</Button>}
          {!readOnly && <Button icon={<CheckCheck aria-hidden className="size-4" />} loading={complete.isPending} disabled={missing > 0} title={missing ? `${missing} question(s) still need a mark` : undefined} onClick={() => complete.mutate()}>Complete script</Button>}
        </div>
      </div>
      {(save.isError || complete.isError) && <div className="px-4 pt-3 sm:px-6 lg:px-8"><Alert tone="danger">{message(save.error ?? complete.error)}</Alert></div>}

      <div className="grid flex-1 lg:grid-cols-[220px_minmax(0,1fr)_380px]">
        <nav aria-label="Questions" className="border-b border-border bg-surface p-3 lg:border-b-0 lg:border-r">
          <div className="flex gap-1.5 overflow-x-auto lg:flex-col">
            {list.map((it, i) => {
              const en = entries[it.paper_item_id]!;
              return (
                <button key={it.paper_item_id} onClick={() => go(i)} aria-current={i === cur ? "step" : undefined}
                  className={cx("flex min-h-11 shrink-0 items-center gap-2 rounded-lg px-3 text-left text-sm transition", i === cur ? "bg-primary text-on-primary" : "hover:bg-surface-muted")}>
                  <span className="font-semibold tabular-nums">Q{it.position}</span>
                  <span className={cx("hidden flex-1 truncate text-xs lg:block", i === cur ? "opacity-80" : "text-muted")}>{TYPE_LABEL[it.item_type]}</span>
                  <span className="tabular-nums text-xs">{en.marks === "" ? "–" : num(en.marks, 1)}/{num(it.marks, 0)}</span>
                  {en.flags.length > 0 && <Flag aria-label="Flagged" className="size-3" />}
                </button>
              );
            })}
          </div>
          <div className="mt-3 hidden lg:block">
            <Checkbox label="Show auto-marked questions" checked={showObjective} onChange={(ev) => { setShowObjective(ev.target.checked); setCur(0); }} />
            <p className="mt-3 flex items-start gap-1.5 text-xs text-subtle"><Keyboard aria-hidden className="mt-0.5 size-3.5 shrink-0" />J and K or Alt+arrows move between questions. Ctrl+S saves.</p>
          </div>
        </nav>

        <main className="min-w-0 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto flex max-w-3xl flex-col gap-5">
            <div className="flex items-center gap-2 text-sm text-muted">
              <span className="font-semibold text-text">Question {item.position}</span><span>·</span><span>{TYPE_LABEL[item.item_type]}</span><span>·</span><span>{num(item.marks, 0)} marks</span>
              {item.response?.flagged && <Badge tone="warning">Candidate flagged this</Badge>}
            </div>
            {item.set_stimulus && <Html html={item.set_stimulus} className="rounded-lg border-l-4 border-primary/40 bg-surface-muted/60 p-4 text-sm" />}
            <Html html={item.stem_html} className="text-[15px]" />
            <section aria-label="Candidate's answer" className="rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)]">
              <p className="mb-3 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-subtle">Candidate's answer{["long", "short", "calculation"].includes(item.item_type) && <span className="normal-case tracking-normal">{wordCount(item.response?.answer)} words</span>}</p>
              <AnswerView itemType={item.item_type} answer={item.response?.answer} options={item.options} answerText={item.response?.answer_text} />
            </section>
            <div className="flex justify-between">
              <Button variant="ghost" icon={<ChevronLeft aria-hidden className="size-4" />} disabled={cur === 0} onClick={() => go(cur - 1)}>Previous</Button>
              <Button variant="ghost" disabled={cur >= list.length - 1} onClick={() => go(cur + 1)}>Next<ChevronRight aria-hidden className="ml-1 size-4" /></Button>
            </div>
          </div>
        </main>

        <aside aria-label="Mark" className="border-t border-border bg-surface lg:border-l lg:border-t-0">
          <div className="flex flex-col gap-5 p-4 sm:p-5 lg:sticky lg:top-[72px] lg:max-h-[calc(100vh-80px)] lg:overflow-y-auto">
            {item.auto_markable && <Alert tone="info">Marked automatically: {item.auto_mark !== null ? `${num(item.auto_mark)} of ${num(item.marks, 0)}` : "not answered"}. Change it only if the key is wrong for this answer.</Alert>}
            {item.rubric && (
              <section aria-label="Rubric" className="flex flex-col gap-4">
                {item.rubric.map((c, ci) => (
                  <fieldset key={c.id}>
                    <legend className="mb-1.5 text-sm font-semibold">{c.criterion}</legend>
                    <div className="grid grid-cols-2 gap-1.5">
                      {c.levels.map((l) => {
                        const on = e.levels[c.id]?.level === l.label;
                        const sug = e.ai?.levels.find((x) => x.criterion_id === c.id)?.level === l.label;
                        return (
                          <button key={l.label} type="button" disabled={readOnly} aria-pressed={on} onClick={() => pickLevel(c, l)} title={l.descriptor}
                            className={cx("relative flex min-h-12 flex-col items-start rounded-lg border px-2.5 py-1.5 text-left text-xs transition",
                              on ? "border-primary bg-primary-soft ring-1 ring-primary" : "border-border hover:border-border-strong")}>
                            <span className="text-base font-semibold tabular-nums">{l.marks}</span><span className="leading-tight text-muted">{l.label}</span>
                            {sug && <Bot aria-label="AI suggestion" className="absolute right-1.5 top-1.5 size-3.5 text-info" />}
                          </button>
                        );
                      })}
                    </div>
                    {ci === 0 && null}
                  </fieldset>
                ))}
              </section>
            )}
            <div className="flex items-end gap-3">
              <label className="flex-1">
                <span className="mb-1 block text-sm font-medium">Mark</span>
                <span className="flex items-center gap-2">
                  <Input inputMode="decimal" disabled={readOnly} value={e.marks} className="h-14 w-24 text-center text-2xl font-semibold tabular-nums"
                    aria-invalid={Number(e.marks) > Number(item.marks) || undefined}
                    onChange={(ev) => upd({ marks: ev.target.value.replace(/[^\d.]/g, "") })} />
                  <span className="text-lg text-muted">/ {num(item.marks, 0)}</span>
                </span>
              </label>
              {!readOnly && !item.rubric && (
                <div className="flex flex-wrap gap-1">{[0, Number(item.marks) / 2, Number(item.marks)].map((v) => <Button key={v} size="sm" variant="secondary" onClick={() => upd({ marks: String(v) })}>{num(v, 1)}</Button>)}</div>
              )}
            </div>
            {Number(e.marks) > Number(item.marks) && <p role="alert" className="text-sm font-medium text-danger">The mark cannot be more than {num(item.marks, 0)}.</p>}

            {s.assessment.ai_suggestions_enabled && !item.auto_markable && !readOnly && <AiPanel assignmentId={s.assignment_id} item={item} entry={e} onUse={(sg) => {
              const levels = Object.fromEntries(sg.levels.map((l) => [l.criterion_id, { level: l.level, marks: l.marks }]));
              setEntries((p) => ({ ...p, [item.paper_item_id]: { ...p[item.paper_item_id]!, levels, marks: String(sg.total), ai: sg, dirty: true } }));
            }} onLoad={(sg) => setEntries((p) => ({ ...p, [item.paper_item_id]: { ...p[item.paper_item_id]!, ai: sg } }))} />}

            <label><span className="mb-1 block text-sm font-medium">Comment</span>
              <Textarea rows={3} disabled={readOnly} value={e.comment} onChange={(ev) => upd({ comment: ev.target.value })} placeholder="Feedback the candidate sees after results are released" /></label>
            <fieldset><legend className="mb-1.5 text-sm font-medium">Flags</legend>
              <div className="flex flex-wrap gap-1.5">
                {FLAGS.map(([k, l]) => {
                  const on = e.flags.includes(k);
                  return <button key={k} type="button" disabled={readOnly} aria-pressed={on} onClick={() => upd({ flags: on ? e.flags.filter((x) => x !== k) : [...e.flags, k] })}
                    className={cx("min-h-8 rounded-full border px-3 text-xs font-medium", on ? (k === "suspected_misconduct" ? "border-danger bg-danger-soft text-danger" : "border-warning bg-warning-soft text-warning") : "border-border hover:border-border-strong")}>{l}</button>;
                })}
              </div>
            </fieldset>
            {(item.memo.explanation || item.memo.key) && (
              <details className="rounded-lg bg-surface-muted/70 p-3 text-sm" open={!item.auto_markable}>
                <summary className="cursor-pointer font-semibold">Memo</summary>
                {item.memo.explanation && <Html html={item.memo.explanation} className="mt-2" />}
                {item.memo.key && <pre className="mt-2 whitespace-pre-wrap font-mono text-xs">{JSON.stringify(item.memo.key, null, 1)}</pre>}
              </details>
            )}
            {item.exemplars.length > 0 && (
              <details className="rounded-lg border border-border p-3 text-sm"><summary className="cursor-pointer font-semibold">Marked examples ({item.exemplars.length})</summary>
                {item.exemplars.map((x, i) => <div key={i} className="mt-3 border-t border-border pt-3"><Badge>{num(x.marks)} marks</Badge><Html html={x.answer_html} className="mt-1" />{x.note && <p className="mt-1 text-xs text-muted">{x.note}</p>}</div>)}
              </details>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

function AiPanel({ assignmentId, item, entry, onUse, onLoad }: { assignmentId: string; item: ScriptItem; entry: Entry; onUse: (s: Suggestion) => void; onLoad: (s: Suggestion) => void }) {
  const m = useMutation({ mutationFn: () => get<Suggestion>(`/marking/assignments/${assignmentId}/suggestion`, { paper_item_id: item.paper_item_id }), onSuccess: onLoad });
  const sg = entry.ai;
  const differs = useMemo(() => sg && entry.marks !== "" && Math.abs(Number(entry.marks) - sg.total) >= 0.5, [sg, entry.marks]);
  return (
    <section aria-label="AI suggestion" className="rounded-lg border border-info/30 bg-info-soft/50 p-3">
      <div className="flex items-center gap-2"><Bot aria-hidden className="size-4 text-info" /><p className="flex-1 text-sm font-semibold">AI suggestion</p>
        {!sg && <Button size="sm" variant="secondary" loading={m.isPending} onClick={() => m.mutate()}>Suggest</Button>}</div>
      {m.isError && <p className="mt-2 text-sm text-danger">{message(m.error)}</p>}
      {sg && (
        <div className="mt-2 flex flex-col gap-2 text-sm">
          <p><span className="text-lg font-semibold tabular-nums">{num(sg.total, 1)}</span> / {num(item.marks, 0)} <span className="text-muted">· confidence {Math.round(sg.confidence * 100)}%</span></p>
          {sg.evidence.length > 0 && <blockquote className="border-l-2 border-info/50 pl-2 text-xs italic text-muted">“{sg.evidence[0]!.slice(0, 160)}”</blockquote>}
          <p className="text-xs text-muted">The suggestion is a starting point. You decide the mark; the model never sees the candidate's name.</p>
          <div className="flex gap-2"><Button size="sm" onClick={() => onUse(sg)}>Use these levels</Button>{differs && <Badge tone="warning">Differs from your mark</Badge>}</div>
        </div>
      )}
    </section>
  );
}
