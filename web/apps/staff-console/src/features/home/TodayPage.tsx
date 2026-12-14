import { get, type Me } from "@assess/api-client";
import { Button, EmptyState, Hero, HeroButton, KpiCard, SectionCard, Skeleton } from "@assess/ui";
import { formatDate, formatTime, relative } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import {
  BookCheck, CalendarClock, ChevronRight, ClipboardCheck, HeartHandshake, Library, MonitorPlay, PenLine, Scale, ShieldAlert,
} from "lucide-react";
import { Link, useNavigate } from "react-router";
import { auth, hasRole, ROLE } from "../../lib/auth";
import { Status } from "../../lib/ui";

interface Counts { items_to_review: number; moderation: number; marking: number; discrepancies: number; appeals: number; accommodations: number; cases: number; alerts: number }
interface SessionRow {
  id: string; name: string; starts_at: string; duration_min: number; status: string; venue_name: string; subject_code: string;
  candidates: number; present: number; submitted: number;
}
interface Assignment { id: string; status: string; assessment_name: string; subject_code: string; script_code: string; role: string }
interface Task { id: string; target_type: string; status: string; title: string; subject_code: string; due_on: string | null; is_external: boolean }

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

/** Today: what is waiting for this person, in priority order. Each role sees only its own work. */
export function TodayPage() {
  const me = auth((s) => s.me) as Me;
  const nav = useNavigate();
  const can = (k: keyof typeof ROLE) => hasRole(me, ...ROLE[k]);
  const counts = useQuery({ queryKey: ["home", "counts"], queryFn: () => get<Counts>("/me/worklist-counts") });
  const sessions = useQuery({
    queryKey: ["sessions", "upcoming"],
    queryFn: () => get<SessionRow[]>("/sessions", { from_: new Date(Date.now() - 6 * 3600_000).toISOString() }),
    enabled: can("exams") || can("invigilate"),
  });
  const marking = useQuery({ queryKey: ["marking", "assignments"], queryFn: () => get<Assignment[]>("/marking/assignments"), enabled: can("mark") });
  const tasks = useQuery({ queryKey: ["moderation", "tasks"], queryFn: () => get<Task[]>("/moderation-tasks"), enabled: can("moderate") });
  const c = counts.data;
  const live = sessions.data?.filter((s) => ["open", "started", "paused"].includes(s.status)) ?? [];
  const open = marking.data?.filter((a) => a.status !== "done") ?? [];
  const pending = tasks.data?.filter((t) => t.status !== "completed") ?? [];

  const kpis = [
    can("invigilate") && { icon: MonitorPlay, label: "Live alerts", value: c?.alerts, to: live[0] ? `/invigilate/${live[0].id}` : "/invigilate", tone: (c?.alerts ? "danger" : "primary") as "danger" | "primary", hint: `${live.length} live session${live.length === 1 ? "" : "s"}` },
    can("mark") && { icon: PenLine, label: "Scripts to mark", value: c?.marking, to: "/marking", tone: "primary" as const, hint: "Assigned to you" },
    can("moderate") && { icon: BookCheck, label: "Moderation tasks", value: c?.moderation, to: "/moderation", tone: "accent" as const, hint: "Papers and marks" },
    hasRole(me, "moderator", "hod") && { icon: Library, label: "Items to review", value: c?.items_to_review, to: "/items?status=in_review", tone: "accent" as const, hint: "From your subjects" },
    can("batches") && { icon: ClipboardCheck, label: "Open discrepancies", value: c?.discrepancies, to: "/batches", tone: (c?.discrepancies ? "warning" : "primary") as "warning" | "primary", hint: "Double-marking differences" },
    can("appeals") && { icon: Scale, label: "Appeals waiting", value: c?.appeals, to: "/appeals", tone: (c?.appeals ? "warning" : "primary") as "warning" | "primary", hint: "Triage or decision" },
    hasRole(me, "accessibility_officer") && { icon: HeartHandshake, label: "Accommodation requests", value: c?.accommodations, to: "/accommodations", tone: "warning" as const, hint: "Waiting for a decision" },
    hasRole(me, "integrity_officer") && { icon: ShieldAlert, label: "Open cases", value: c?.cases, to: "/integrity", tone: "danger" as const, hint: "Integrity investigations" },
  ].filter(Boolean) as Array<{ icon: typeof PenLine; label: string; value: number | undefined; to: string; tone: "primary" | "accent" | "warning" | "danger"; hint: string }>;

  return (
    <div className="flex flex-col gap-6">
      <Hero
        eyebrow={formatDate(new Date())}
        title={`${greeting()}, ${me.display_name.replace(/^Dr /, "").split(" ")[0]}`}
        subtitle={me.department ? `${me.department}${me.subjects.length ? ` · ${me.subjects.map((s) => s.code).join(", ")}` : ""}` : "Here is what needs you today."}
        actions={<>
          {live[0] && can("invigilate") && <HeroButton icon={<MonitorPlay aria-hidden className="size-4" />} onClick={() => nav(`/invigilate/${live[0]!.id}`)}>Open live monitor</HeroButton>}
          {open[0] && <HeroButton icon={<PenLine aria-hidden className="size-4" />} onClick={() => nav(`/marking/${open[0]!.id}`)}>Continue marking</HeroButton>}
          {pending[0] && <HeroButton icon={<BookCheck aria-hidden className="size-4" />} onClick={() => nav(`/moderation/${pending[0]!.id}`)}>Next moderation task</HeroButton>}
        </>}
      />

      {kpis.length > 0 && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
          {kpis.map((k) => counts.isPending
            ? <Skeleton key={k.label} className="h-36" />
            : <KpiCard key={k.label} icon={k.icon} label={k.label} value={k.value ?? 0} hint={k.hint} tone={k.tone} onClick={() => nav(k.to)} />)}
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        {(can("exams") || can("invigilate")) && (
          <SectionCard title="Sessions" icon={CalendarClock} action={<Link className="text-sm font-medium text-primary" to="/sessions">All sessions</Link>}>
            {sessions.isPending ? <Skeleton className="h-32" /> : !sessions.data?.length ? (
              <EmptyState title="No sessions coming up">Scheduled sessions appear here from six hours before they start.</EmptyState>
            ) : (
              <ul className="-mx-2 flex flex-col">
                {sessions.data.slice(0, 6).map((s) => {
                  const isLive = ["open", "started", "paused"].includes(s.status);
                  return (
                    <li key={s.id}>
                      <Link to={isLive && can("invigilate") ? `/invigilate/${s.id}` : `/sessions/${s.id}`}
                        className="group flex min-h-16 items-center gap-3 rounded-lg px-2 py-2 hover:bg-surface-muted">
                        <span className="grid w-14 shrink-0 text-center">
                          <span className="text-lg font-semibold tabular-nums">{formatTime(s.starts_at)}</span>
                          <span className="text-xs text-subtle">{formatDate(s.starts_at).slice(5)}</span>
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{s.subject_code} · {s.venue_name}</span>
                          <span className="block text-sm text-muted">
                            {s.candidates} candidates{isLive ? ` · ${s.present} present · ${s.submitted} submitted` : ` · ${s.duration_min} min · ${relative(s.starts_at)}`}
                          </span>
                        </span>
                        <Status value={s.status} label={isLive ? "Live" : undefined} />
                        <ChevronRight aria-hidden className="size-4 text-subtle group-hover:text-text" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </SectionCard>
        )}

        {can("mark") && (
          <SectionCard title="My marking" icon={PenLine} action={<Link className="text-sm font-medium text-primary" to="/marking">All scripts</Link>}>
            {marking.isPending ? <Skeleton className="h-32" /> : !open.length ? (
              <EmptyState title="Nothing to mark">You have no scripts waiting. New allocations appear here.</EmptyState>
            ) : (
              <div className="flex flex-col gap-3">
                {Object.entries(open.reduce<Record<string, Assignment[]>>((acc, a) => { (acc[a.assessment_name] ??= []).push(a); return acc; }, {})).map(([name, list]) => (
                  <div key={name} className="flex items-center gap-3 rounded-lg border border-border p-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">{name}</p>
                      <p className="text-sm text-muted">{list.length} script{list.length === 1 ? "" : "s"} · {list.filter((a) => a.status === "in_progress").length} started</p>
                    </div>
                    <Button size="sm" onClick={() => nav(`/marking/${(list.find((a) => a.status === "in_progress") ?? list[0])!.id}`)}>Mark</Button>
                  </div>
                ))}
              </div>
            )}
          </SectionCard>
        )}

        {can("moderate") && (
          <SectionCard title="Moderation" icon={BookCheck} action={<Link className="text-sm font-medium text-primary" to="/moderation">All tasks</Link>}>
            {tasks.isPending ? <Skeleton className="h-32" /> : !pending.length ? (
              <EmptyState title="No moderation waiting">Papers and marking samples assigned to you appear here.</EmptyState>
            ) : (
              <ul className="-mx-2 flex flex-col">
                {pending.map((t) => (
                  <li key={t.id}>
                    <Link to={`/moderation/${t.id}`} className="flex min-h-14 items-center gap-3 rounded-lg px-2 py-2 hover:bg-surface-muted">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{t.title}</span>
                        <span className="block text-sm text-muted">{t.target_type === "paper_version" ? "Paper" : "Marks sample"}{t.is_external ? " · external" : ""}{t.due_on ? ` · due ${formatDate(t.due_on)}` : ""}</span>
                      </span>
                      <Status value={t.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
        )}
      </div>
    </div>
  );
}
