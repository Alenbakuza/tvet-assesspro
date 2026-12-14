import { get } from "@assess/api-client";
import { Badge, Button, EmptyState, PageHeader, ProgressBar, Skeleton } from "@assess/ui";
import { human } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, PenLine } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Status } from "../../lib/ui";

export interface Assignment {
  id: string; role: string; status: string; started_at: string | null; completed_at: string | null; batch_id: string; batch_name: string; batch_status: string;
  assessment_name: string; total_marks: string; subject_code: string; marked_items: number; script_code: string;
}

/** M-01: the marker's allocation. Scripts are anonymous: markers see a script code, never a name. */
export function MarkingPage() {
  const nav = useNavigate();
  const [show, setShow] = useState<"open" | "done">("open");
  const q = useQuery({ queryKey: ["marking", "assignments"], queryFn: () => get<Assignment[]>("/marking/assignments") });
  const all = q.data ?? [];
  const batches = Object.values(all.reduce<Record<string, { name: string; assessment: string; code: string; rows: Assignment[] }>>((acc, a) => {
    (acc[a.batch_id] ??= { name: a.batch_name, assessment: a.assessment_name, code: a.subject_code, rows: [] }).rows.push(a);
    return acc;
  }, {}));

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Marking" subtitle="Scripts allocated to you. Names are hidden until results are approved." />
      <div role="tablist" className="flex w-fit gap-1 rounded-lg bg-surface-muted p-1">
        {(["open", "done"] as const).map((w) => (
          <button key={w} role="tab" aria-selected={show === w} onClick={() => setShow(w)}
            className={`min-h-9 rounded-md px-4 text-sm font-medium ${show === w ? "bg-surface shadow-[var(--shadow-card)]" : "text-muted hover:text-text"}`}>{w === "open" ? "To mark" : "Completed"}</button>
        ))}
      </div>
      {q.isPending ? <Skeleton className="h-64" /> : batches.length === 0 ? (
        <EmptyState icon={<PenLine aria-hidden className="size-8" />} title="No scripts allocated">The head of department allocates scripts when a marking batch opens.</EmptyState>
      ) : batches.map((b) => {
        const done = b.rows.filter((r) => r.status === "done").length;
        const rows = b.rows.filter((r) => (show === "done" ? r.status === "done" : r.status !== "done"));
        const next = b.rows.find((r) => r.status === "in_progress") ?? b.rows.find((r) => r.status === "assigned");
        return (
          <section key={b.name} className="overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface shadow-[var(--shadow-card)]">
            <header className="flex flex-wrap items-center gap-4 border-b border-border p-5">
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-primary">{b.code} · {b.name}</p>
                <p className="font-semibold">{b.assessment}</p>
                <div className="mt-2 max-w-sm"><ProgressBar value={(done / b.rows.length) * 100} label={`${done} of ${b.rows.length} scripts done`} /></div>
              </div>
              {next && <Button onClick={() => nav(`/marking/${next.id}`)}>{next.status === "in_progress" ? "Continue marking" : "Start marking"}</Button>}
            </header>
            {rows.length === 0 ? <p className="p-5 text-sm text-muted">{show === "open" ? <span className="inline-flex items-center gap-2"><CheckCircle2 aria-hidden className="size-4 text-success" />All scripts in this batch are done.</span> : "None completed yet."}</p> : (
              <ul className="grid gap-px bg-border sm:grid-cols-2 xl:grid-cols-4">
                {rows.map((a) => (
                  <li key={a.id} className="bg-surface">
                    <Link to={`/marking/${a.id}`} className="flex min-h-16 items-center gap-3 px-5 py-3 hover:bg-surface-muted">
                      <span className="min-w-0 flex-1">
                        <span className="block font-mono text-sm font-semibold">{a.script_code}</span>
                        <span className="text-xs text-muted">{a.marked_items} marked · {human(a.role)} marker</span>
                      </span>
                      {a.role !== "first" && <Badge tone="info">{human(a.role)}</Badge>}
                      <Status value={a.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}
