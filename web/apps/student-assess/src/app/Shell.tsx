import { get } from "@assess/api-client";
import { LanguageSwitcher, SignOutButton, useMe } from "@assess/auth";
import { useTranslation } from "@assess/i18n";
import { Avatar, useOnline } from "@assess/ui";
import { useQuery } from "@tanstack/react-query";
import { cx as clsx } from "@assess/utils";
import { Bell, CalendarClock, GraduationCap, House, LifeBuoy, NotebookPen, Trophy, WifiOff, type LucideIcon } from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useEffect } from "react";
import { auth } from "../lib/auth";

interface Item { to: string; label: string; icon: LucideIcon; end?: boolean; badge?: number }

/**
 * One layout that is a phone app below 1024 px (bottom tabs, spec 9.2) and a full web app above it
 * (left navigation, wider two-column pages), so students get the same features on either.
 */
export function Shell() {
  const { t } = useTranslation();
  const me = useMe(auth);
  const online = useOnline();
  const loc = useLocation();
  useEffect(() => { document.getElementById("main")?.focus({ preventScroll: true }); window.scrollTo(0, 0); }, [loc.pathname]);
  const counts = useQuery({ queryKey: ["me", "notifications"], queryFn: () => get<{ unread: number }>("/me/notifications"), refetchInterval: 60_000 });
  const nav: Item[] = [
    { to: "/", label: t("student.home"), icon: House, end: true },
    { to: "/exams", label: t("student.exams"), icon: CalendarClock },
    { to: "/results", label: t("student.results"), icon: Trophy },
    { to: "/practice", label: t("student.practice"), icon: NotebookPen },
    { to: "/support", label: t("student.support"), icon: LifeBuoy },
  ];
  const name = me.student ? `${me.student.first_name} ${me.student.last_name}` : me.display_name;
  const bell = (
    <NavLink to="/notifications" aria-label={`${t("student.notifications")}${counts.data?.unread ? ` (${counts.data.unread})` : ""}`}
      className={({ isActive }) => clsx("relative grid size-11 place-items-center rounded-full hover:bg-surface-muted", isActive && "text-primary")}>
      <Bell aria-hidden className="size-5" />
      {!!counts.data?.unread && <span className="absolute right-2 top-2 size-2.5 rounded-full bg-highlight ring-2 ring-surface" />}
    </NavLink>
  );
  return (
    <div className="min-h-dvh bg-canvas lg:grid lg:grid-cols-[260px_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">{t("common.skip", { defaultValue: "Skip to content" })}</a>
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-border bg-surface lg:flex">
        <div className="flex items-center gap-3 px-5 py-5">
          <span className="grid size-10 place-items-center rounded-xl bg-primary text-on-primary"><GraduationCap aria-hidden className="size-5" /></span>
          <div><p className="font-semibold leading-tight">{t("common.appName")}</p><p className="text-xs text-muted">{t("common.tagline")}</p></div>
        </div>
        <nav aria-label="Main" className="flex flex-col gap-0.5 px-3">
          {[...nav, { to: "/notifications", label: t("student.notifications"), icon: Bell, badge: counts.data?.unread }].map((i) => (
            <NavLink key={i.to} to={i.to} end={i.end} className={({ isActive }) => clsx("flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium", isActive ? "bg-primary-soft text-primary" : "text-muted hover:bg-surface-muted hover:text-text")}>
              <i.icon aria-hidden className="size-5" /><span className="flex-1">{i.label}</span>
              {!!i.badge && <span className="rounded-full bg-highlight px-2 text-xs font-semibold leading-5 text-on-highlight">{i.badge}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto flex flex-col gap-3 border-t border-border p-4">
          <div className="flex items-center gap-3"><Avatar name={name} /><div className="min-w-0"><p className="truncate text-sm font-medium">{name}</p><p className="truncate text-xs text-muted">{me.student?.student_no} · {me.student?.programme}</p></div></div>
          <div className="flex items-center justify-between"><LanguageSwitcher compact /><SignOutButton store={auth} compact /></div>
        </div>
      </aside>

      <div className="flex min-h-dvh flex-col">
        {/* Phone top bar */}
        <header className="sticky top-0 z-30 flex min-h-14 items-center gap-2 border-b border-border bg-surface/95 px-4 backdrop-blur lg:hidden">
          <span className="grid size-8 place-items-center rounded-lg bg-primary text-on-primary"><GraduationCap aria-hidden className="size-4" /></span>
          <span className="flex-1 truncate font-semibold">{t("common.appName")}</span>
          <LanguageSwitcher compact />{bell}
        </header>
        {!online && <div role="status" className="flex items-center gap-2 bg-warning-soft px-4 py-2 text-sm text-text"><WifiOff aria-hidden className="size-4 text-warning" />{t("common.offline")}</div>}
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1100px] flex-1 px-4 pb-28 pt-5 outline-none md:px-8 lg:pb-12 lg:pt-8">
          <Outlet />
        </main>
        {/* Phone bottom tabs */}
        <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden">
          <ul className="grid grid-cols-5">
            {nav.map((i) => (
              <li key={i.to}><NavLink to={i.to} end={i.end} className={({ isActive }) => clsx("flex min-h-15 flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium", isActive ? "text-primary" : "text-muted")}>
                {({ isActive }) => <><span className={clsx("grid h-7 w-12 place-items-center rounded-full transition", isActive && "bg-primary-soft")}><i.icon aria-hidden className={clsx("size-5", isActive && "stroke-[2.4]")} /></span>{i.label}</>}
              </NavLink></li>
            ))}
          </ul>
        </nav>
      </div>
    </div>
  );
}
