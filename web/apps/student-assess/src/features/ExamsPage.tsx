import { get } from "@assess/api-client";
import { statusLabel, useTranslation } from "@assess/i18n";
import { Badge, Card, EmptyState, PageHeader } from "@assess/ui";
import { cx, formatTime } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { CalendarX2, CheckCircle2, Clock, MapPin, Receipt, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import type { MyExam } from "../lib/types";
import { QueryView } from "../lib/ui";

/** Live countdown to a start time; switches to "in progress" once the session has started. */
export function Countdown({ to, status }: { to: string; status: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(t); }, []);
  const ms = new Date(to).getTime() - now;
  if (status === "started" || status === "paused" || ms <= 0) return <p className="inline-flex w-fit items-center gap-2 rounded-full bg-info-soft px-3 py-1 text-sm font-medium text-info"><Clock aria-hidden className="size-4" />In progress now</p>;
  const d = Math.floor(ms / 86_400_000), h = Math.floor((ms % 86_400_000) / 3_600_000), m = Math.floor((ms % 3_600_000) / 60_000), s = Math.floor((ms % 60_000) / 1000);
  const cells = d > 0 ? [[d, "days"], [h, "hours"], [m, "min"]] : [[h, "hours"], [m, "min"], [s, "sec"]];
  return (
    <div className="flex gap-2" role="timer" aria-label={`Starts in ${d ? `${d} days ` : ""}${h} hours ${m} minutes`}>
      {cells.map(([v, l]) => <div key={l} className="min-w-16 rounded-xl bg-surface-muted px-3 py-2 text-center"><p className="text-xl font-semibold tabular-nums">{String(v).padStart(2, "0")}</p><p className="text-xs text-muted">{l}</p></div>)}
    </div>
  );
}

const dayKey = (iso: string) => new Date(iso).toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" });

/** ST-01 exam timetable: date, time, venue, seat and the support that applies, plus receipts for written exams. */
export function ExamsPage() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["me", "exams"], queryFn: () => get<MyExam[]>("/me/exams") });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("student.exams")} subtitle={t("student.admission")} />
      <QueryView query={q}>{(list) => {
        if (!list.length) return <EmptyState icon={<CalendarX2 aria-hidden className="size-8" />} title={t("student.noExams")} />;
        const now = Date.now();
        const isPast = (e: MyExam) => !!e.submitted_at || ["closed", "cancelled"].includes(e.status) || new Date(e.starts_at).getTime() + e.total_minutes * 60000 < now;
        const upcoming = list.filter((e) => !isPast(e)).sort((a, b) => a.starts_at.localeCompare(b.starts_at));
        const past = list.filter(isPast).sort((a, b) => b.starts_at.localeCompare(a.starts_at));
        const groups = upcoming.reduce<Record<string, MyExam[]>>((acc, e) => ((acc[dayKey(e.starts_at)] ??= []).push(e), acc), {});
        return (
          <>
            {Object.entries(groups).map(([day, es]) => (
              <section key={day} aria-label={day}>
                <h2 className="mb-2 text-sm font-semibold uppercase tracking-wider text-subtle">{day}</h2>
                <div className="grid gap-3 md:grid-cols-2">{es.map((e) => <ExamCard key={e.id} e={e} />)}</div>
              </section>
            ))}
            {!upcoming.length && <Card className="p-5 text-muted">{t("student.noExams")}</Card>}
            {past.length > 0 && (
              <section aria-label="Written">
                <h2 className="mb-2 mt-2 text-sm font-semibold uppercase tracking-wider text-subtle">Written</h2>
                <ul className="flex flex-col divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
                  {past.map((e) => (
                    <li key={e.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                      <span className="min-w-0 flex-1"><span className="block font-medium">{e.subject_name}</span><span className="text-sm text-muted">{new Date(e.starts_at).toLocaleDateString("en-ZA", { day: "numeric", month: "short", year: "numeric" })} · {e.venue_name}</span></span>
                      {e.receipt_ref ? <span className="inline-flex items-center gap-1.5 font-mono text-xs text-muted"><Receipt aria-hidden className="size-4" />{e.receipt_ref}</span> : <Badge>{statusLabel(t, e.attempt_status ?? e.candidate_status)}</Badge>}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        );
      }}</QueryView>
    </div>
  );
}

function ExamCard({ e }: { e: MyExam }) {
  const { t } = useTranslation();
  const live = e.status === "started" || e.status === "paused";
  return (
    <Card className={cx("flex flex-col gap-4 p-5", live && "border-info ring-2 ring-info/30")}>
      <div className="flex items-start justify-between gap-3">
        <div><p className="text-xs font-semibold uppercase tracking-wider text-primary">{e.subject_code}</p><p className="mt-0.5 text-lg font-semibold leading-snug">{e.subject_name}</p><p className="text-sm text-muted">{e.assessment_name.split(" · ")[1] ?? ""}</p></div>
        <span className="rounded-xl bg-surface-muted px-3 py-2 text-center"><span className="block text-lg font-semibold tabular-nums">{formatTime(e.starts_at)}</span><span className="text-xs text-muted">{e.total_minutes} min</span></span>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div><dt className="text-subtle">{t("student.venue")}</dt><dd className="flex items-center gap-1 font-medium"><MapPin aria-hidden className="size-4 text-subtle" />{e.venue_name}</dd></div>
        <div><dt className="text-subtle">Seat</dt><dd className="font-medium">{e.seat_no ?? "Given on the day"}</dd></div>
        <div><dt className="text-subtle">Candidate code</dt><dd className="font-mono font-medium">{e.candidate_code}</dd></div>
        <div><dt className="text-subtle">Marks</dt><dd className="font-medium tabular-nums">{Number(e.total_marks)}</dd></div>
      </dl>
      {(e.extra_minutes > 0 || e.accommodations.length > 0) && (
        <p className="flex items-start gap-2 rounded-lg bg-info-soft p-3 text-sm"><Sparkles aria-hidden className="mt-0.5 size-4 shrink-0 text-info" />
          <span>{e.extra_minutes > 0 && <>{t("student.extraTime", { label: `${e.extra_minutes} min` })}. </>}{e.accommodations.map((a) => a.label).join(", ")}</span></p>
      )}
      {e.receipt_ref ? <p className="flex items-center gap-2 text-sm text-success"><CheckCircle2 aria-hidden className="size-4" />Submitted · <span className="font-mono">{e.receipt_ref}</span></p> : <Countdown to={e.starts_at} status={e.status} />}
    </Card>
  );
}
