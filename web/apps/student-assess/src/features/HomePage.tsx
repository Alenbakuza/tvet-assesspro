import { get } from "@assess/api-client";
import { useMe } from "@assess/auth";
import { useTranslation } from "@assess/i18n";
import { Card, Hero, HeroButton, SectionCard, Skeleton } from "@assess/ui";
import { cx, formatDate, formatTime, num, relative } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Bell, CalendarClock, MapPin, NotebookPen, Trophy } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { auth } from "../lib/auth";
import type { MyExam, MyResult, Notice, PracticeTest } from "../lib/types";
import { Countdown } from "./ExamsPage";

export function HomePage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const me = useMe(auth);
  const exams = useQuery({ queryKey: ["me", "exams"], queryFn: () => get<MyExam[]>("/me/exams") });
  const results = useQuery({ queryKey: ["me", "results"], queryFn: () => get<MyResult[]>("/me/results") });
  const practice = useQuery({ queryKey: ["practice"], queryFn: () => get<PracticeTest[]>("/exam/practice-tests") });
  const notes = useQuery({ queryKey: ["me", "notifications"], queryFn: () => get<{ items: Notice[]; unread: number }>("/me/notifications") });
  const now = Date.now();
  const upcoming = (exams.data ?? []).filter((e) => ["scheduled", "open", "started", "paused"].includes(e.status) && new Date(e.starts_at).getTime() + e.total_minutes * 60000 > now)
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  const next = upcoming[0];
  const latest = [...(results.data ?? [])].sort((a, b) => b.released_at.localeCompare(a.released_at))[0];
  const first = me.student?.first_name ?? me.display_name;
  return (
    <div className="flex flex-col gap-5">
      <Hero eyebrow={me.student?.programme} title={t("student.greeting", { name: first })}
        subtitle={next ? (new Date(next.starts_at).getTime() <= now ? `${next.subject_code} is being written now.` : `${next.subject_code} is ${relative(next.starts_at)}. ${t("student.admission")}`) : t("student.noExams")}
        actions={next ? <HeroButton onClick={() => nav("/exams")} icon={<CalendarClock aria-hidden className="size-4" />}>{t("student.exams")}</HeroButton> : <HeroButton onClick={() => nav("/practice")} icon={<NotebookPen aria-hidden className="size-4" />}>{t("student.practice")}</HeroButton>} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <SectionCard title={t("student.nextExam")} icon={CalendarClock} action={<Link to="/exams" className="text-sm font-medium text-primary">{t("common.more")}</Link>}>
          {exams.isPending ? <Skeleton className="h-28" /> : !next ? <p className="text-muted">{t("student.noExams")}</p> : (
            <div className="flex flex-col gap-4">
              <div className="flex items-start gap-4">
                <div className="grid w-16 shrink-0 place-items-center rounded-xl bg-primary-soft py-2 text-primary">
                  <span className="text-xs font-semibold uppercase">{new Date(next.starts_at).toLocaleDateString("en-ZA", { month: "short" })}</span>
                  <span className="text-2xl font-semibold leading-none tabular-nums">{new Date(next.starts_at).getDate()}</span>
                </div>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{next.subject_name}</p>
                  <p className="text-sm text-muted">{formatTime(next.starts_at)} · {t("student.duration", { minutes: next.total_minutes })}</p>
                  <p className="mt-1 flex items-center gap-1 text-sm text-muted"><MapPin aria-hidden className="size-4" />{next.venue_name}, {next.campus}{next.seat_no ? ` · ${t("student.seat", { seat: next.seat_no })}` : ""}</p>
                </div>
              </div>
              <Countdown to={next.starts_at} status={next.status} />
              {upcoming.length > 1 && <p className="text-sm text-muted">Then {upcoming.slice(1, 3).map((e) => `${e.subject_code} on ${formatDate(e.starts_at)}`).join(", ")}.</p>}
            </div>
          )}
        </SectionCard>
        <SectionCard title={t("student.results")} icon={Trophy} action={<Link to="/results" className="text-sm font-medium text-primary">{t("common.more")}</Link>}>
          {results.isPending ? <Skeleton className="h-28" /> : !latest ? <p className="text-muted">{t("student.noResults")}</p> : (
            <Link to="/results" className="group flex items-center gap-4">
              <span className={cx("grid size-20 shrink-0 place-items-center rounded-2xl text-2xl font-semibold tabular-nums", latest.passed ? "bg-success-soft text-success" : "bg-warning-soft text-warning")}>{num(latest.percentage, 0)}%</span>
              <span className="min-w-0 flex-1"><span className="block font-semibold">{latest.subject_name}</span><span className="block text-sm text-muted">{latest.assessment_name.split(" · ")[1] ?? latest.kind}</span>
                <span className={cx("mt-1 inline-block text-sm font-medium", latest.passed ? "text-success" : "text-warning")}>{latest.passed ? t("student.passed") : t("student.notPassed")}{latest.symbol ? ` · symbol ${latest.symbol}` : ""}</span></span>
              <ArrowRight aria-hidden className="size-5 text-subtle transition group-hover:translate-x-0.5" />
            </Link>
          )}
        </SectionCard>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard title={t("student.practice")} icon={NotebookPen}>
          {!practice.data?.length ? <p className="text-muted">No practice tests for your subjects yet.</p> : (
            <ul className="flex flex-col gap-2">{practice.data.slice(0, 3).map((p) => (
              <li key={p.id}><Link to={`/practice/${p.id}`} className="flex min-h-14 items-center gap-3 rounded-lg border border-border px-3 hover:bg-surface-muted">
                <span className="min-w-0 flex-1"><span className="block truncate font-medium">{p.name}</span><span className="text-sm text-muted">{p.items} questions · {p.duration_min} min{p.best_pct !== null ? ` · best ${num(p.best_pct, 0)}%` : ""}</span></span>
                <span className="text-sm font-semibold text-primary">{t("student.start")}</span></Link></li>
            ))}</ul>
          )}
        </SectionCard>
        <SectionCard title={t("student.notifications")} icon={Bell} action={<Link to="/notifications" className="text-sm font-medium text-primary">{t("common.more")}</Link>}>
          {!notes.data?.items.length ? <p className="text-muted">Nothing new.</p> : (
            <ul className="flex flex-col gap-3">{notes.data.items.slice(0, 3).map((n) => (
              <li key={n.id} className="flex gap-3 text-sm"><span className={cx("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-border" : "bg-highlight")} /><span><span className="block">{n.text}</span><span className="text-xs text-subtle">{relative(n.created_at)}</span></span></li>
            ))}</ul>
          )}
        </SectionCard>
      </div>
      <Card className="p-4 text-sm text-muted">{t("student.admission")}</Card>
    </div>
  );
}
