import { get, post } from "@assess/api-client";
import { useTranslation } from "@assess/i18n";
import { Alert, AnswerInput, type AnswerValue, Button, Card, EmptyState, Html, PageHeader, ProgressRing } from "@assess/ui";
import { cx, num, relative } from "@assess/utils";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, Clock, NotebookPen, RotateCcw, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { message } from "../lib/errors";
import type { PracticeTest } from "../lib/types";
import { QueryView } from "../lib/ui";

interface PItem { id: string; number: number; item_type: string; stem_html: string; options: Array<{ label: string; body_html: string }>; matching: { left: string[]; right: string[] } | null; blanks: number | null }
interface PTest { id: string; name: string; duration_min: number; permitted_tools: string[]; items: PItem[] }
interface Feedback { id: string; awarded: string | number | null; max: string | number; auto_marked: boolean; explanation: string | null; correct: string[] }
interface Outcome { score: string | number; max_score: string | number; pct: number; feedback: Feedback[] }

/** ST-06 practice tests: the exam client's answer controls, marked at once, with explanations. They never count. */
export function PracticePage() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["practice"], queryFn: () => get<PracticeTest[]>("/exam/practice-tests") });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("student.practice")} subtitle={t("student.practiceIntro")} />
      <QueryView query={q}>{(list) => !list.length ? <EmptyState icon={<NotebookPen aria-hidden className="size-8" />} title="No practice tests yet">Your lecturers publish practice tests before exams.</EmptyState> : (
        <ul className="grid gap-4 md:grid-cols-2">
          {list.map((p) => (
            <li key={p.id}><Card className="flex h-full flex-col gap-4 p-5">
              <div className="flex items-start gap-4">
                <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-accent/15 text-primary"><NotebookPen aria-hidden className="size-6" /></span>
                <div className="min-w-0 flex-1"><p className="text-xs font-semibold uppercase tracking-wider text-primary">{p.subject_code}</p><p className="font-semibold">{p.name}</p><p className="text-sm text-muted">{p.items} questions · about {p.duration_min} minutes</p></div>
              </div>
              <div className="mt-auto flex items-center justify-between gap-3 border-t border-border pt-3">
                <span className="text-sm text-muted">{p.tries ? <>Best <span className="font-semibold text-text">{num(p.best_pct, 0)}%</span> · {p.tries} {p.tries === 1 ? "try" : "tries"}</> : "Not tried yet"}</span>
                <Link to={`/practice/${p.id}`} className="inline-flex min-h-11 items-center rounded-[var(--radius-control)] bg-primary px-5 text-sm font-semibold text-on-primary hover:bg-primary-hover">{p.tries ? "Try again" : t("student.start")}</Link>
              </div>
            </Card></li>
          ))}
        </ul>
      )}</QueryView>
    </div>
  );
}

export function PracticeRunPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["practice", id], queryFn: () => get<PTest>(`/exam/practice-tests/${id}`) });
  return <QueryView query={q}>{(test) => <Run key={test.id} test={test} />}</QueryView>;
}

function Run({ test }: { test: PTest }) {
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<string, AnswerValue>>({});
  const [started] = useState(Date.now());
  const [now, setNow] = useState(Date.now());
  const [attempt, setAttempt] = useState(0);
  const ref = useMemo(() => crypto.randomUUID(), [attempt]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(t); }, []);
  const m = useMutation({ mutationFn: () => post<Outcome>(`/exam/practice-tests/${test.id}/results`, { client_ref: ref, answers: Object.fromEntries(Object.entries(answers).filter(([, v]) => v)) }) });
  const item = test.items[idx]!;
  const answered = test.items.filter((i) => answers[i.id]).length;
  const left = test.duration_min * 60 - (now - started) / 1000;
  const fb = m.data?.feedback.find((f) => f.id === item.id);
  const done = !!m.data;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader back={<Link to="/practice" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Practice</Link>} title={test.name}
        actions={!done && <span className={cx("inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-semibold tabular-nums", left < 120 ? "bg-warning-soft text-warning" : "bg-surface-muted")}><Clock aria-hidden className="size-4" />{left > 0 ? `${Math.floor(left / 60)}:${String(Math.floor(left % 60)).padStart(2, "0")}` : "Time is up"}</span>} />
      {done && (
        <Card className="flex flex-wrap items-center gap-5 p-5">
          <ProgressRing value={m.data.pct} size={96} stroke={10} label={`${m.data.pct} percent`}><span className="text-xl font-semibold tabular-nums">{num(m.data.pct, 0)}%</span></ProgressRing>
          <div className="min-w-0 flex-1"><p className="text-lg font-semibold">You scored {Number(m.data.score)} out of {Number(m.data.max_score)}</p><p className="text-sm text-muted">Go through each question to see the right answer and why. Written answers are not marked in practice.</p></div>
          <Button variant="secondary" icon={<RotateCcw aria-hidden className="size-4" />} onClick={() => { setAnswers({}); setIdx(0); m.reset(); setAttempt((a) => a + 1); }}>Try again</Button>
        </Card>
      )}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_240px]">
        <Card className="p-5 md:p-7">
          <p className="text-sm font-semibold text-muted">Question {idx + 1} of {test.items.length}</p>
          <Html html={item.stem_html} className="mt-3 text-[1.0625rem] leading-relaxed" />
          <div className="mt-5"><AnswerInput key={item.id + attempt} item={item} value={answers[item.id] ?? null} disabled={done} correct={fb?.correct} allowPaste onChange={(v) => setAnswers((a) => ({ ...a, [item.id]: v }))} /></div>
          {fb && (
            <div className={cx("mt-5 rounded-xl p-4 text-sm", !fb.auto_marked ? "bg-surface-muted" : Number(fb.awarded) >= Number(fb.max) ? "bg-success-soft" : "bg-danger-soft")}>
              <p className="flex items-center gap-2 font-semibold">{!fb.auto_marked ? "Not marked in practice" : Number(fb.awarded) >= Number(fb.max) ? <><CheckCircle2 aria-hidden className="size-4 text-success" />Correct</> : <><XCircle aria-hidden className="size-4 text-danger" />Not quite{fb.correct.length ? ` · the answer is ${fb.correct.join(", ")}` : ""}</>}</p>
              {fb.explanation && <Html html={fb.explanation} className="mt-1 text-text" />}
            </div>
          )}
          <div className="mt-6 flex justify-between gap-3">
            <Button variant="secondary" disabled={idx === 0} onClick={() => setIdx(idx - 1)} icon={<ChevronLeft aria-hidden className="size-4" />}>Previous</Button>
            {idx < test.items.length - 1 ? <Button onClick={() => setIdx(idx + 1)}>Next<ChevronRight aria-hidden className="size-4" /></Button>
              : !done && <Button loading={m.isPending} onClick={() => m.mutate()}>Mark my answers</Button>}
          </div>
          {m.isError && <div className="mt-3"><Alert tone="danger">{message(m.error)}</Alert></div>}
        </Card>
        <Card className="h-fit p-4">
          <p className="text-sm font-semibold">{answered} of {test.items.length} answered</p>
          <ol className="mt-3 grid grid-cols-5 gap-1.5 lg:grid-cols-4">
            {test.items.map((it, i) => {
              const f = m.data?.feedback.find((x) => x.id === it.id);
              const tone = f ? (!f.auto_marked ? "bg-surface-muted" : Number(f.awarded) >= Number(f.max) ? "bg-success text-white" : "bg-danger text-white") : answers[it.id] ? "bg-primary text-on-primary" : "border border-border-strong";
              return <li key={it.id}><button type="button" onClick={() => setIdx(i)} aria-current={i === idx ? "step" : undefined} className={cx("h-10 w-full rounded-lg text-sm font-semibold tabular-nums", tone, i === idx && "ring-2 ring-highlight ring-offset-2 ring-offset-surface")}>{i + 1}</button></li>;
            })}
          </ol>
          {!done && <Button className="mt-4 w-full" variant="secondary" loading={m.isPending} onClick={() => m.mutate()}>Mark my answers</Button>}
          <p className="mt-3 text-xs text-subtle">Started {relative(new Date(started).toISOString())}. Practice results only show to you.</p>
        </Card>
      </div>
    </div>
  );
}
