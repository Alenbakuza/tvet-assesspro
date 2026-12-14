import { get } from "@assess/api-client";
import { Badge, EmptyState, PageHeader, Skeleton } from "@assess/ui";
import { formatDate, human, num, relative } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Scale } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Status } from "../../lib/ui";

export interface AppealRow {
  id: string; reference: string; kind: "query" | "appeal"; status: string; outcome: string | null; reason: string; submitted_at: string; decided_at: string | null;
  decision_note: string | null; previous_marks: string; remark_marks: string | null; final_marks: string | null; result_id: string; raw_marks: string;
  percentage: string; symbol: string; assessment_name: string; total_marks: string; subject_code: string; subject_name: string; student_no: string;
  student_name: string; decided_by: string | null; script_code: string; evidence_file_ids: string[];
}

const STAGES: Array<[string, string]> = [["", "All open"], ["submitted", "New"], ["accepted", "Accepted"], ["remarking", "Re-marking"], ["decision_pending", "Decision due"], ["decided", "Decided"], ["closed", "Closed"]];

/** R-06: queries and appeals against released results, by stage. */
export function AppealsPage() {
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["appeals", status], queryFn: () => get<AppealRow[]>("/appeals", { status: status || undefined }) });
  const rows = (q.data ?? []).filter((a) => status || !["closed", "rejected"].includes(a.status));
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Appeals" subtitle="Students query or appeal a released result. Re-marks go to a marker who has not seen the script." />
      <div role="tablist" className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
        {STAGES.map(([k, l]) => (
          <button key={k || "all"} role="tab" aria-selected={status === k} onClick={() => setStatus(k)}
            className={`min-h-9 shrink-0 rounded-full px-3.5 text-sm font-medium ${status === k ? "bg-text text-canvas" : "bg-surface text-muted ring-1 ring-border hover:text-text"}`}>{l}</button>
        ))}
      </div>
      {q.isPending ? <Skeleton className="h-40" /> : !rows.length ? <EmptyState icon={<Scale aria-hidden className="size-8" />} title="No appeals here">Appeals arrive from the student app within the appeal window after release.</EmptyState> : (
        <ul className="flex flex-col gap-2">
          {rows.map((a) => (
            <li key={a.id}>
              <Link to={`/appeals/${a.id}`} className="group flex flex-wrap items-center gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] hover:border-border-strong">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-warning-soft text-warning"><Scale aria-hidden className="size-5" /></span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2 text-sm"><span className="font-mono text-xs text-subtle">{a.reference}</span><Badge tone={a.kind === "appeal" ? "warning" : "info"}>{human(a.kind)}</Badge><span className="text-xs text-subtle">{relative(a.submitted_at)}</span></span>
                  <span className="mt-0.5 block font-medium">{a.student_name} · {a.subject_code}</span>
                  <span className="line-clamp-1 text-sm text-muted">{a.reason}</span>
                </span>
                <span className="text-right text-sm"><span className="block font-semibold tabular-nums">{num(a.previous_marks)}{a.final_marks ? ` → ${num(a.final_marks)}` : ""}</span><span className="text-xs text-subtle">of {num(a.total_marks, 0)} · {formatDate(a.submitted_at)}</span></span>
                <Status value={a.outcome ?? a.status} />
                <ChevronRight aria-hidden className="size-4 text-subtle group-hover:text-text" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
