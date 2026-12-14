import { get, type Me } from "@assess/api-client";
import { DevSignIn, RequireAuth, SignOutButton } from "@assess/auth";
import { AppShell, Avatar, type Command, type NavGroup } from "@assess/ui";
import { human } from "@assess/utils";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, BookCheck, CalendarClock, ClipboardCheck, FileStack, Gauge, HeartHandshake, Home, Library, MonitorPlay, PenLine,
  Scale, ScrollText, Settings, ShieldAlert, Users, Building2, CalendarDays, Award,
} from "lucide-react";
import { Outlet } from "react-router";
import { auth, hasRole, ROLE } from "../lib/auth";

interface Counts { items_to_review: number; moderation: number; marking: number; discrepancies: number; appeals: number; accommodations: number; cases: number; alerts: number }

function Shell() {
  const me = auth((s) => s.me) as Me;
  const can = (k: keyof typeof ROLE) => hasRole(me, ...ROLE[k]);
  const counts = useQuery({ queryKey: ["home", "counts"], queryFn: () => get<Counts>("/me/worklist-counts"), refetchInterval: 60_000 });
  const c = counts.data;
  const groups: NavGroup[] = [
    { items: [{ to: "/", label: "Today", icon: Home, end: true }] },
    ...(can("author") || can("moderate") ? [{
      heading: "Papers",
      items: [
        ...(can("author") ? [{ to: "/items", label: "Item bank", icon: Library, badge: c?.items_to_review || undefined },
                             { to: "/assessments", label: "Assessments", icon: FileStack }] : []),
        ...(can("moderate") ? [{ to: "/moderation", label: "Moderation", icon: BookCheck, badge: c?.moderation || undefined }] : []),
      ],
    }] : []),
    ...(can("exams") || can("invigilate") ? [{
      heading: "Exams",
      items: [
        { to: "/sessions", label: "Sessions", icon: CalendarClock },
        ...(can("invigilate") ? [{ to: "/invigilate", label: "Invigilate", icon: MonitorPlay, badge: c?.alerts || undefined }] : []),
      ],
    }] : []),
    ...(can("mark") || can("batches") ? [{
      heading: "Marking",
      items: [
        ...(can("mark") ? [{ to: "/marking", label: "My marking", icon: PenLine, badge: c?.marking || undefined }] : []),
        ...(can("batches") ? [{ to: "/batches", label: "Marking batches", icon: ClipboardCheck, badge: c?.discrepancies || undefined }] : []),
      ],
    }] : []),
    ...(can("results") || can("appeals") ? [{
      heading: "Results",
      items: [
        { to: "/results", label: "Results", icon: Award },
        { to: "/appeals", label: "Appeals", icon: Scale, badge: c?.appeals || undefined },
      ],
    }] : []),
    ...(can("access") || can("integrity") ? [{
      heading: "Support and integrity",
      items: [
        ...(can("access") ? [{ to: "/accommodations", label: "Accommodations", icon: HeartHandshake, badge: c?.accommodations || undefined }] : []),
        ...(can("integrity") ? [{ to: "/integrity", label: "Integrity", icon: ShieldAlert, badge: c?.cases || undefined }] : []),
      ],
    }] : []),
    ...(can("analytics") ? [{ heading: "Insight", items: [{ to: "/analytics", label: "Analytics", icon: BarChart3 }] }] : []),
    ...(can("admin") || can("audit") ? [{
      heading: "Administration",
      items: [
        ...(can("admin") ? [
          { to: "/admin/venues", label: "Venues and labs", icon: Building2 },
          { to: "/admin/calendar", label: "Exam calendar", icon: CalendarDays },
          { to: "/admin/grading", label: "Grade scales", icon: Gauge },
          { to: "/admin/staff", label: "Staff access", icon: Users },
          { to: "/admin/settings", label: "Settings", icon: Settings },
        ] : []),
        { to: "/admin/audit", label: "Audit log", icon: ScrollText },
      ],
    }] : []),
  ];
  const commands: Command[] = [
    ...(can("author") ? [{ id: "new-item", label: "Write a new item", group: "Actions", icon: Library, to: "/items/new", keywords: "question create author" }] : []),
    ...(can("exams") ? [{ id: "new-session", label: "Schedule a session", group: "Actions", icon: CalendarClock, to: "/sessions?new=1", keywords: "exam venue lab" }] : []),
  ];
  return (
    <AppShell
      appName="AssessPro"
      tagline="Staff console"
      groups={groups}
      mobileTabs={4}
      commands={commands}
      skipLabel="Skip to main content"
      offlineLabel="You are offline. Changes cannot be saved until you reconnect."
      searchLabel="Search pages and actions"
      user={
        <div className="flex items-center gap-3 rounded-lg p-2">
          <Avatar name={me.display_name} />
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium text-white">{me.display_name}</p>
            <p className="truncate text-xs text-[var(--color-sidebar-text)]">{me.roles.map(human).join(", ")}</p>
          </div>
          <SignOutButton store={auth} compact className="inline-flex size-10 items-center justify-center rounded-full text-[var(--color-sidebar-text)] hover:bg-white/10 hover:text-white" />
        </div>
      }
      topRight={<span className="lg:hidden"><SignOutButton store={auth} compact /></span>}
    >
      <Outlet />
    </AppShell>
  );
}

export function Layout() {
  return (
    <RequireAuth
      store={auth}
      signIn={
        <DevSignIn
          store={auth}
          kinds={["staff"]}
          title="Sign in to AssessPro"
          intro="College staff sign in with their college account."
          panel={{
            title: "From the item bank to released results",
            text: "Write and moderate papers, run computer-lab sessions, mark on screen and release results with a full audit trail.",
            points: ["Blueprint-checked papers with two-stage approval", "Live lab monitor with autosave and recovery", "Blind double marking, moderation and appeals"],
          }}
        />
      }
    >
      <Shell />
    </RequireAuth>
  );
}
