import { get } from "@assess/api-client";
import { Badge, EmptyState, PageHeader, Skeleton } from "@assess/ui";
import { formatDate, human, relative } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { BookCheck, ChevronRight, FileText, PenLine } from "lucide-react";
import { Link } from "react-router";
import { Status } from "../../lib/ui";

export interface ModerationTask {
  id: string; target_type: "paper_version" | "marking_batch"; status: string; decision: string | null; due_on: string | null; is_external: boolean;
  created_at: string; target_ref: string; title: string; subject_code: string; version: number | null;
}

/** A-11: the moderator's queue, papers and marking samples, open work first. */
export function ModerationPage() {
  const q = useQuery({ queryKey: ["moderation", "tasks"], queryFn: () => get<ModerationTask[]>("/moderation-tasks") });
  const open = q.data?.filter((t) => t.status !== "completed") ?? [];
  const done = q.data?.filter((t) => t.status === "completed") ?? [];
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Moderation" subtitle="Check papers before they are written and marking before results are released." />
      {q.isPending ? <Skeleton className="h-48" /> : (
        <>
          <section aria-labelledby="open-h" className="flex flex-col gap-3">
            <h2 id="open-h" className="text-sm font-semibold uppercase tracking-wider text-subtle">Waiting for you · {open.length}</h2>
            {open.length === 0 ? <EmptyState icon={<BookCheck aria-hidden className="size-8" />} title="Nothing to moderate">New papers and marking samples assigned to you appear here.</EmptyState>
              : <ul className="grid gap-3 md:grid-cols-2">{open.map((t) => <TaskCard key={t.id} t={t} />)}</ul>}
          </section>
          {done.length > 0 && (
            <section aria-labelledby="done-h" className="flex flex-col gap-3">
              <h2 id="done-h" className="text-sm font-semibold uppercase tracking-wider text-subtle">Completed</h2>
              <ul className="divide-y divide-border overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface">
                {done.map((t) => (
                  <li key={t.id}>
                    <Link to={`/moderation/${t.id}`} className="flex min-h-14 items-center gap-3 px-4 py-2 hover:bg-surface-muted">
                      {t.target_type === "paper_version" ? <FileText aria-hidden className="size-4 text-subtle" /> : <PenLine aria-hidden className="size-4 text-subtle" />}
                      <span className="min-w-0 flex-1 truncate text-sm">{t.title}</span>
                      <Status value={t.decision ?? t.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function TaskCard({ t }: { t: ModerationTask }) {
  const overdue = t.due_on && new Date(t.due_on) < new Date();
  return (
    <li>
      <Link to={`/moderation/${t.id}`} className="group flex h-full items-start gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-5 shadow-[var(--shadow-card)] transition hover:border-border-strong hover:shadow-[var(--shadow-raised)]">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
          {t.target_type === "paper_version" ? <FileText aria-hidden className="size-5" /> : <PenLine aria-hidden className="size-5" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-xs font-semibold uppercase tracking-wider text-subtle">{t.target_type === "paper_version" ? `Paper · version ${t.version}` : "Marking sample"}{t.is_external ? " · external" : ""}</span>
          <span className="mt-0.5 block font-semibold leading-snug">{t.title}</span>
          <span className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
            <Status value={t.status} />
            {t.due_on && <Badge tone={overdue ? "danger" : "neutral"}>Due {formatDate(t.due_on)}</Badge>}
            <span className="text-xs">assigned {relative(t.created_at)}</span>
          </span>
        </span>
        <ChevronRight aria-hidden className="mt-1 size-5 text-subtle group-hover:text-text" />
      </Link>
    </li>
  );
}

export const targetLabel = (t: string) => (t === "paper_version" ? "Paper" : human(t));
