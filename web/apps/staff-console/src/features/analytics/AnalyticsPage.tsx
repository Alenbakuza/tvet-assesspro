import { get } from "@assess/api-client";
import { Badge, Funnel, KpiCard, PageHeader, SectionCard, Skeleton } from "@assess/ui";
import { formatDateTime, human, num } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, ClipboardCheck, Library, PenLine, Scale, ShieldAlert } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { Status } from "../../lib/ui";
import type { AssessmentRow } from "../assessments/AssessmentsPage";

interface Overview {
  assessments: Record<string, number>; sessions: Record<string, number>; marking: { scripts: number; done: number };
  subjects: Array<{ code: string; name: string; n: number; mean: number | null; pass_rate: number | null; suppressed: boolean }>;
  appeals: Record<string, number>; appeal_outcomes: Record<string, number>; integrity: Record<string, number>; item_bank: Record<string, number>; items_flagged: number;
  upcoming: Array<{ id: string; name: string; starts_at: string; status: string; venue: string; subject_code: string; candidates: number }>; min_group_size: number;
}

const sum = (o: Record<string, number>) => Object.values(o).reduce((a, b) => a + b, 0);

/** N-01: the period at a glance. Groups smaller than the minimum are suppressed so no individual can be identified. */
export function AnalyticsPage() {
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["analytics", "overview"], queryFn: () => get<Overview>("/analytics/overview") });
  const as = useQuery({ queryKey: ["assessments", ""], queryFn: () => get<AssessmentRow[]>("/assessments") });
  if (!q.data) return <Skeleton className="h-96" />;
  const o = q.data;
  const bank = o.item_bank;
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Insights" subtitle={`This period across your subjects. Groups under ${o.min_group_size} candidates are hidden to protect privacy.`} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <KpiCard icon={Library} label="Items in use or approved" value={(bank.approved ?? 0) + (bank.in_use ?? 0)} hint={`${bank.in_review ?? 0} in review · ${bank.draft ?? 0} drafts`} onClick={() => nav("/items")} />
        <KpiCard icon={BarChart3} label="Weak items" value={o.items_flagged} hint="Low discrimination" tone={o.items_flagged ? "warning" : "primary"} onClick={() => nav("/items?sort=discrimination")} />
        <KpiCard icon={PenLine} label="Scripts marked" value={`${o.marking.done}/${o.marking.scripts}`} hint={`${Math.round((o.marking.done / Math.max(1, o.marking.scripts)) * 100)}% done`} tone="accent" onClick={() => nav("/batches")} />
        <KpiCard icon={ClipboardCheck} label="Sessions" value={sum(o.sessions)} hint={`${o.sessions.live ?? 0} live · ${o.sessions.upcoming ?? 0} upcoming`} onClick={() => nav("/sessions")} />
        <KpiCard icon={Scale} label="Appeals open" value={sum(o.appeals)} hint={Object.entries(o.appeals).map(([k, v]) => `${v} ${human(k).toLowerCase()}`).join(" · ") || "None"} tone={sum(o.appeals) ? "warning" : "primary"} onClick={() => nav("/appeals")} />
        <KpiCard icon={ShieldAlert} label="Integrity cases" value={sum(o.integrity)} hint={Object.entries(o.integrity).map(([k, v]) => `${v} ${human(k).toLowerCase()}`).join(" · ") || "None"} tone={sum(o.integrity) ? "danger" : "primary"} onClick={() => nav("/integrity")} />
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <SectionCard title="Assessment pipeline">
          <Funnel label="Assessments by stage" steps={["planned", "paper_in_progress", "scheduled", "written", "marking", "approved", "released"].map((s) => ({ label: human(s), value: o.assessments[s] ?? 0 }))} />
        </SectionCard>
        <SectionCard title="Released results by subject">
          {!o.subjects.length ? <p className="text-sm text-muted">No released results yet.</p> : (
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wider text-subtle"><tr><th className="py-2 font-semibold">Subject</th><th className="py-2 text-right font-semibold">Candidates</th><th className="py-2 text-right font-semibold">Mean</th><th className="py-2 text-right font-semibold">Pass rate</th></tr></thead>
              <tbody>{o.subjects.map((s) => (
                <tr key={s.code} className="border-t border-border"><td className="py-2"><span className="font-medium">{s.code}</span> <span className="text-muted">{s.name}</span></td><td className="py-2 text-right tabular-nums">{s.n}</td>
                  {s.suppressed ? <td colSpan={2} className="py-2 text-right text-subtle">Hidden (small group)</td> : <><td className="py-2 text-right tabular-nums">{num(s.mean, 1)}%</td><td className="py-2 text-right tabular-nums">{num(s.pass_rate, 1)}%</td></>}</tr>
              ))}</tbody>
            </table>
          )}
        </SectionCard>
      </div>
      <SectionCard title="Assessment reports">
        <ul className="grid gap-2 md:grid-cols-2">
          {as.data?.filter((a) => ["marking", "approved", "released"].includes(a.status)).map((a) => (
            <li key={a.id}><Link to={`/analytics/${a.id}`} className="flex min-h-14 items-center gap-3 rounded-lg border border-border px-4 py-2 hover:bg-surface-muted"><span className="min-w-0 flex-1"><span className="block truncate font-medium">{a.name}</span><span className="text-xs text-muted">{a.subject_code}</span></span><Status value={a.status} /></Link></li>
          ))}
        </ul>
      </SectionCard>
      {o.upcoming.length > 0 && (
        <SectionCard title="Coming up">
          <ul className="flex flex-col gap-1 text-sm">{o.upcoming.map((u) => <li key={u.id} className="flex items-center gap-3"><span className="w-40 text-muted">{formatDateTime(u.starts_at)}</span><span className="flex-1">{u.subject_code} · {u.venue} · {u.candidates} candidates</span><Badge>{human(u.status)}</Badge></li>)}</ul>
        </SectionCard>
      )}
    </div>
  );
}
