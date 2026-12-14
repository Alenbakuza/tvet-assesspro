import { get } from "@assess/api-client";
import { Badge, BarChart, Card, PageHeader, SectionCard, Skeleton, Stat } from "@assess/ui";
import { cx, human, num } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router";

interface Data {
  assessment: { id: string; name: string; subject_code: string; subject: string; total_marks: string; pass_mark_pct: string };
  test: { n: number; mean: number; sd: number; reliability: number | null; pass_rate: number };
  distribution: Array<{ band: string; from: number; to: number; count: number }>;
  items: Array<{ paper_item_id: string; position: number; question_id: string; stem: string; item_type: string; topic: string; cognitive_level: string; marks: string; n: number;
    facility: number; discrimination: number | null; omit_rate: number; mean_time_sec: number | null; distractors: Record<string, number> | null; flag: string | null }>;
  groups: Array<{ campus: string; n: number; mean: number | null; pass_rate: number | null; suppressed: boolean }>; min_group_size: number; reliability_note: string;
}

/** N-02: test and item analysis for one assessment, for moderators and the HoD to improve the bank. */
export function AssessmentAnalyticsPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["analytics", id], queryFn: () => get<Data>(`/analytics/assessments/${id}`) });
  if (!q.data) return <Skeleton className="h-96" />;
  const d = q.data;
  const pass = Number(d.assessment.pass_mark_pct);
  return (
    <div className="flex flex-col gap-5">
      <PageHeader back={<Link to="/analytics" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Insights</Link>}
        title={d.assessment.name} subtitle={`${d.assessment.subject_code} · ${d.test.n} candidates with marks`} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card className="p-4"><Stat label="Mean" value={`${num(d.test.mean, 1)}%`} hint={`SD ${num(d.test.sd, 1)}`} /></Card>
        <Card className="p-4"><Stat label="Pass rate" value={`${num(d.test.pass_rate, 1)}%`} hint={`pass mark ${num(pass, 0)}%`} tone="success" /></Card>
        <Card className="p-4"><Stat label="Reliability" value={d.test.reliability !== null ? num(d.test.reliability, 2) : "—"} hint={d.reliability_note} tone={d.test.reliability !== null && d.test.reliability < 0.7 ? "warning" : undefined} /></Card>
        <Card className="p-4"><Stat label="Weak items" value={d.items.filter((i) => i.flag).length} hint="Flagged for review" /></Card>
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <SectionCard title="Score distribution"><BarChart label="Candidates per score band" unit="" data={d.distribution.map((b) => ({ label: b.band, value: b.count, muted: b.to <= pass }))} /></SectionCard>
        <SectionCard title="By campus">
          <ul className="flex flex-col gap-3">{d.groups.map((g) => (
            <li key={g.campus} className="flex items-center gap-3 text-sm"><span className="flex-1 font-medium">{g.campus}</span><span className="text-muted">{g.n} candidates</span>
              {g.suppressed ? <Badge>Hidden</Badge> : <span className="w-40 text-right tabular-nums">{num(g.mean, 1)}% mean · {num(g.pass_rate, 0)}% pass</span>}</li>
          ))}</ul>
          <p className="mt-3 text-xs text-subtle">Groups under {d.min_group_size} are hidden.</p>
        </SectionCard>
      </div>
      <SectionCard title="Item analysis">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <caption className="sr-only">Facility, discrimination and distractors per question</caption>
            <thead className="text-xs uppercase tracking-wider text-subtle"><tr>
              <th className="py-2 pr-3 font-semibold">Q</th><th className="py-2 pr-3 font-semibold">Question</th><th className="py-2 pr-3 text-right font-semibold">Facility</th>
              <th className="py-2 pr-3 text-right font-semibold">Discrimination</th><th className="py-2 pr-3 text-right font-semibold">Omitted</th><th className="py-2 pr-3 font-semibold">Options chosen</th><th className="py-2 font-semibold" />
            </tr></thead>
            <tbody>
              {d.items.map((it) => {
                const total = it.distractors ? Object.values(it.distractors).reduce((a, b) => a + b, 0) : 0;
                return (
                  <tr key={it.paper_item_id} className="border-t border-border align-top">
                    <td className="py-2.5 pr-3 font-semibold tabular-nums">{it.position}</td>
                    <td className="max-w-sm py-2.5 pr-3"><span className="line-clamp-2">{it.stem}</span><span className="text-xs text-muted">{it.topic} · {human(it.cognitive_level)}</span></td>
                    <td className="py-2.5 pr-3 text-right">
                      <span className="inline-flex items-center gap-2"><span className="h-1.5 w-14 overflow-hidden rounded-full bg-surface-muted"><span className="block h-full rounded-full bg-primary" style={{ width: `${it.facility * 100}%` }} /></span><span className="tabular-nums">{num(it.facility, 2)}</span></span>
                    </td>
                    <td className={cx("py-2.5 pr-3 text-right tabular-nums", it.discrimination !== null && it.discrimination < 0.2 && "font-semibold text-warning")}>{it.discrimination !== null ? num(it.discrimination, 2) : "—"}</td>
                    <td className="py-2.5 pr-3 text-right tabular-nums">{Math.round(it.omit_rate * 100)}%</td>
                    <td className="py-2.5 pr-3">{it.distractors ? (
                      <span className="flex h-5 w-40 overflow-hidden rounded" title={Object.entries(it.distractors).map(([k, v]) => `${k}: ${v}`).join(", ")}>
                        {Object.entries(it.distractors).sort(([a], [b]) => a.localeCompare(b)).map(([k, v], i) => <span key={k} className={cx("grid place-items-center text-[10px] font-semibold text-white", ["bg-primary", "bg-accent", "bg-highlight", "bg-info", "bg-subtle"][i % 5])} style={{ width: `${(v / Math.max(1, total)) * 100}%` }}>{v / total > 0.12 ? k : ""}</span>)}
                      </span>) : <span className="text-subtle">Written</span>}</td>
                    <td className="py-2.5">{it.flag && <Badge tone="warning">{human(it.flag)}</Badge>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </SectionCard>
    </div>
  );
}
