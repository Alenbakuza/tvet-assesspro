import { get } from "@assess/api-client";
import { Badge, EmptyState, PageHeader, Skeleton } from "@assess/ui";
import { formatTime, relative } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, MapPin, MonitorPlay, Users } from "lucide-react";
import { Link } from "react-router";
import { Status } from "../../lib/ui";
import type { SessionRow } from "../sessions/SessionsPage";

/** I-01: the invigilator's sessions for today and the next few days, live ones first. */
export function InvigilatePage() {
  const q = useQuery({
    queryKey: ["sessions", "mine"],
    queryFn: () => get<SessionRow[]>("/sessions", { mine: true, from_: new Date(Date.now() - 12 * 3600_000).toISOString().slice(0, 10) }),
    refetchInterval: 30_000,
  });
  const live = ["open", "started", "paused"];
  const rows = [...(q.data ?? [])].sort((a, b) => Number(live.includes(b.status)) - Number(live.includes(a.status)) || a.starts_at.localeCompare(b.starts_at));
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Invigilation" subtitle="Your sessions. Open one to admit candidates, start the exam and watch the room." />
      {q.isPending ? <Skeleton className="h-40" /> : rows.length === 0 ? (
        <EmptyState icon={<MonitorPlay aria-hidden className="size-8" />} title="No sessions assigned">The exam office assigns invigilators. Your sessions appear here.</EmptyState>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {rows.map((s) => {
            const isLive = live.includes(s.status);
            return (
              <li key={s.id}>
                <Link to={`/invigilate/${s.id}`} className={`group flex h-full flex-col gap-3 rounded-[var(--radius-card)] border p-5 shadow-[var(--shadow-card)] transition hover:shadow-[var(--shadow-raised)] ${isLive ? "border-primary/40 bg-primary-soft/40" : "border-border bg-surface"}`}>
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold uppercase tracking-wider text-primary">{s.subject_code}</p>
                      <p className="font-semibold">{s.assessment_name}</p>
                    </div>
                    {isLive ? <Badge tone="success"><span className="mr-1.5 inline-block size-2 animate-pulse rounded-full bg-success" aria-hidden />Live</Badge> : <Status value={s.status} />}
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
                    <span>{formatTime(s.starts_at)} · {relative(s.starts_at)}</span>
                    <span className="inline-flex items-center gap-1"><MapPin aria-hidden className="size-3.5" />{s.venue_name}</span>
                    <span className="inline-flex items-center gap-1"><Users aria-hidden className="size-3.5" />{isLive ? `${s.present}/${s.candidates} present` : `${s.candidates} candidates`}</span>
                  </div>
                  <span className="mt-auto inline-flex items-center gap-1 text-sm font-medium text-primary">{isLive ? "Open live monitor" : "Prepare the room"}<ChevronRight aria-hidden className="size-4 transition group-hover:translate-x-0.5" /></span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
