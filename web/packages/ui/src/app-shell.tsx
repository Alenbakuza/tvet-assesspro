import * as RD from "@radix-ui/react-dialog";
import { clsx } from "clsx";
import type { LucideIcon } from "lucide-react";
import { ChevronRight, CornerDownLeft, Menu, Monitor, Moon, MoreHorizontal, Search, Sun, WifiOff, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router";
import type { NavItem } from "./shells";
import { useOnline } from "./shells";

/* ---------------------------------------------------------------- theme */

export type ThemeChoice = "light" | "dark" | "system";

function readTheme(): ThemeChoice {
  try {
    const v = localStorage.getItem("assess-theme");
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

function applyTheme(t: ThemeChoice) {
  const root = document.documentElement;
  if (t === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", t);
}

/** Light, dark or follow the device. Remembered per browser; works without storage. */
export function useTheme(): [ThemeChoice, (t: ThemeChoice) => void] {
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  useEffect(() => applyTheme(theme), [theme]);
  const set = (t: ThemeChoice) => {
    setTheme(t);
    try {
      localStorage.setItem("assess-theme", t);
    } catch {
      /* private mode: the choice lasts for this page only */
    }
  };
  return [theme, set];
}

export function ThemeToggle({ labels = { light: "Light theme", dark: "Dark theme", system: "Device theme" } }: { labels?: Record<ThemeChoice, string> }) {
  const [theme, setTheme] = useTheme();
  const next: ThemeChoice = theme === "light" ? "dark" : theme === "dark" ? "system" : "light";
  const Icon = theme === "light" ? Sun : theme === "dark" ? Moon : Monitor;
  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      className="inline-flex size-10 items-center justify-center rounded-full text-muted hover:bg-surface-muted hover:text-text"
      aria-label={`${labels[theme]}. Switch to ${labels[next].toLowerCase()}`}
      title={labels[theme]}
    >
      <Icon aria-hidden className="size-5" />
    </button>
  );
}

/* ---------------------------------------------------------- command palette */

export interface Command {
  id: string;
  label: string;
  group: string;
  icon?: LucideIcon;
  hint?: string;
  keywords?: string;
  to?: string;
  run?: () => void;
}

/** Ctrl/Cmd+K jump-to anywhere: every page plus quick actions, filtered as you type. */
export function CommandPalette({ open, onOpenChange, commands, placeholder = "Search pages and actions" }: { open: boolean; onOpenChange: (o: boolean) => void; commands: Command[]; placeholder?: string }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);
  const results = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    return commands.filter((c) => terms.every((t) => `${c.label} ${c.group} ${c.keywords ?? ""}`.toLowerCase().includes(t)));
  }, [q, commands]);
  useEffect(() => { setActive(0); }, [q, open]);
  useEffect(() => { if (!open) setQ(""); }, [open]);
  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);
  const choose = (c: Command | undefined) => {
    if (!c) return;
    onOpenChange(false);
    if (c.to) navigate(c.to);
    c.run?.();
  };
  let lastGroup = "";
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-[2px]" />
        <RD.Content
          className="fixed left-1/2 top-[12vh] z-50 w-[min(640px,calc(100vw-2rem))] -translate-x-1/2 overflow-hidden rounded-2xl border border-border bg-surface shadow-[var(--shadow-raised)] animate-rise"
          aria-describedby={undefined}
        >
          <RD.Title className="sr-only">Go to</RD.Title>
          <div className="flex items-center gap-3 border-b border-border px-4">
            <Search aria-hidden className="size-5 text-subtle" />
            <input
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)); }
                if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
                if (e.key === "Enter") { e.preventDefault(); choose(results[active]); }
              }}
              placeholder={placeholder}
              aria-label={placeholder}
              role="combobox"
              aria-expanded
              aria-controls="cmdk-list"
              aria-activedescendant={results[active] ? `cmdk-${results[active].id}` : undefined}
              className="h-14 flex-1 bg-transparent text-base outline-none placeholder:text-subtle"
            />
            <kbd className="hidden rounded border border-border px-1.5 py-0.5 text-xs text-subtle sm:block">Esc</kbd>
          </div>
          <ul id="cmdk-list" role="listbox" ref={listRef} className="max-h-[min(60vh,420px)] overflow-y-auto p-2">
            {results.length === 0 && <li className="px-3 py-8 text-center text-sm text-muted">Nothing matches “{q}”.</li>}
            {results.map((c, i) => {
              const heading = c.group !== lastGroup ? c.group : null;
              lastGroup = c.group;
              const Icon = c.icon ?? ChevronRight;
              return (
                <li key={c.id} role="presentation">
                  {heading && <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-subtle">{heading}</p>}
                  <div
                    id={`cmdk-${c.id}`}
                    role="option"
                    aria-selected={i === active}
                    data-index={i}
                    onMouseMove={() => setActive(i)}
                    onClick={() => choose(c)}
                    className={clsx("flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 text-sm", i === active ? "bg-primary-soft text-primary" : "text-text")}
                  >
                    <Icon aria-hidden className="size-4 shrink-0" />
                    <span className="flex-1 truncate">{c.label}</span>
                    {c.hint && <span className="text-xs text-subtle">{c.hint}</span>}
                    {i === active && <CornerDownLeft aria-hidden className="size-4" />}
                  </div>
                </li>
              );
            })}
          </ul>
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

/* ------------------------------------------------------------- app shell */

export interface NavGroup {
  heading?: string;
  items: NavItem[];
}

function SkipLink({ label }: { label: string }) {
  return (
    <a href="#main" className="sr-only z-50 rounded bg-surface px-4 py-2 focus:not-sr-only focus:fixed focus:left-2 focus:top-2">
      {label}
    </a>
  );
}

function Brand({ name, tagline }: { name: string; tagline?: string }) {
  return (
    <span className="flex items-center gap-3">
      <span aria-hidden className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-[#14b8a6] to-[#0f766e] text-sm font-bold text-white shadow-lg shadow-black/20">
        AP
      </span>
      <span className="min-w-0 leading-tight">
        <span className="block truncate font-semibold tracking-tight">{name}</span>
        {tagline && <span className="block truncate text-xs opacity-70">{tagline}</span>}
      </span>
    </span>
  );
}

function SideNav({ groups }: { groups: NavGroup[] }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-5 px-3 py-4">
      {groups.map((g, gi) => (
        <div key={gi}>
          {g.heading && <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--color-sidebar-text)] opacity-60">{g.heading}</p>}
          <ul className="flex flex-col gap-0.5">
            {g.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    clsx(
                      "group relative flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors",
                      isActive ? "bg-[var(--color-sidebar-active)] text-white" : "text-[var(--color-sidebar-text)] hover:bg-white/5 hover:text-white",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && <span aria-hidden className="absolute inset-y-2 left-0 w-1 rounded-r bg-[#fb923c]" />}
                      <item.icon aria-hidden className="size-[18px] shrink-0" />
                      <span className="flex-1 truncate">{item.label}</span>
                      {item.badge ? <span className="rounded-full bg-[#ea580c] px-1.5 text-[11px] font-semibold leading-5 text-white">{item.badge}</span> : null}
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/**
 * One responsive shell for all three apps (spec 9.2).
 * - Desktop (1024 px and up): dark sidebar with every section, a top bar with search (Ctrl+K),
 *   theme, language and account, and content up to 1440 px.
 * - Phone and tablet: a top bar and a bottom tab bar with the first `mobileTabs` items; the
 *   rest open from "More". Targets are at least 44 px.
 */
export function AppShell({
  appName,
  tagline,
  groups,
  mobileTabs = 4,
  topRight,
  user,
  banner,
  commands = [],
  skipLabel,
  offlineLabel,
  moreLabel = "More",
  searchLabel = "Search",
  children,
}: {
  appName: string;
  tagline?: string;
  groups: NavGroup[];
  mobileTabs?: number;
  topRight?: ReactNode;
  user?: ReactNode;
  banner?: ReactNode;
  commands?: Command[];
  skipLabel: string;
  offlineLabel: string;
  moreLabel?: string;
  searchLabel?: string;
  children: ReactNode;
}) {
  const online = useOnline();
  const location = useLocation();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  useEffect(() => setDrawer(false), [location.pathname]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const all = groups.flatMap((g) => g.items);
  const tabs = all.slice(0, mobileTabs);
  const rest = all.length > mobileTabs;
  const navCommands: Command[] = useMemo(
    () => [...groups.flatMap((g) => g.items.map((i) => ({ id: `nav:${i.to}`, label: i.label, group: g.heading ?? "Go to", icon: i.icon, to: i.to }))), ...commands],
    [groups, commands],
  );
  const restBadge = all.slice(mobileTabs).reduce((n, i) => n + (i.badge ?? 0), 0);

  return (
    <div className="flex min-h-dvh bg-canvas">
      <SkipLink label={skipLabel} />

      {/* desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh w-[264px] shrink-0 flex-col overflow-y-auto bg-[var(--color-sidebar)] text-white lg:flex">
        <div className="flex h-16 items-center px-5">
          <Brand name={appName} tagline={tagline} />
        </div>
        <div className="flex-1"><SideNav groups={groups} /></div>
        {user && <div className="border-t border-white/10 p-3 text-sm">{user}</div>}
      </aside>

      {/* phone drawer for items that do not fit in the tab bar */}
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label={moreLabel}>
          <div className="absolute inset-0 bg-black/50" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] flex-col overflow-y-auto bg-[var(--color-sidebar)] text-white shadow-xl animate-rise">
            <div className="flex h-16 items-center justify-between px-4">
              <Brand name={appName} tagline={tagline} />
              <button className="inline-flex size-11 items-center justify-center rounded-full hover:bg-white/10" aria-label="Close" onClick={() => setDrawer(false)}>
                <X aria-hidden className="size-5" />
              </button>
            </div>
            <div className="flex-1"><SideNav groups={groups} /></div>
            <div className="flex items-center gap-2 border-t border-white/10 px-4 py-2 text-sm text-[var(--color-sidebar-text)] sm:hidden [&_button]:text-inherit">
              <ThemeToggle /> <span>Theme</span>
            </div>
            {user && <div className="border-t border-white/10 p-3 text-sm">{user}</div>}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b border-border bg-surface/85 px-3 backdrop-blur-md md:px-6">
          <button className="inline-flex size-11 items-center justify-center rounded-full hover:bg-surface-muted lg:hidden" aria-label={moreLabel} onClick={() => setDrawer(true)}>
            <Menu aria-hidden className="size-5" />
          </button>
          <span className="flex min-w-0 items-center gap-2 font-semibold tracking-tight lg:hidden">
            <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-[#14b8a6] to-[#0f766e] text-[11px] font-bold text-white">AP</span>
            <span className="hidden truncate sm:inline">{appName}</span>
          </span>
          <button
            type="button"
            onClick={() => setPalette(true)}
            className="ml-auto hidden h-10 w-full max-w-md items-center gap-2 rounded-full border border-border bg-surface-muted px-4 text-sm text-subtle hover:border-border-strong md:flex lg:ml-0"
          >
            <Search aria-hidden className="size-4" />
            <span className="flex-1 text-left">{searchLabel}</span>
            <kbd className="rounded border border-border bg-surface px-1.5 text-[11px]">Ctrl K</kbd>
          </button>
          <button type="button" onClick={() => setPalette(true)} className="ml-auto inline-flex size-10 items-center justify-center rounded-full text-muted hover:bg-surface-muted md:hidden" aria-label={searchLabel}>
            <Search aria-hidden className="size-5" />
          </button>
          <div className="flex items-center gap-1 md:ml-auto">
            <span className="hidden sm:inline-flex"><ThemeToggle /></span>
            {topRight}
          </div>
        </header>
        {!online && (
          <div role="status" className="flex items-start gap-2 bg-warning-soft px-4 py-2 text-sm md:px-6">
            <WifiOff aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
            <span className="text-text">{offlineLabel}</span>
          </div>
        )}
        {banner}
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1440px] flex-1 px-4 pb-28 pt-5 outline-none md:px-6 lg:px-8 lg:pb-10 lg:pt-7">
          {children}
        </main>
      </div>

      {/* phone tab bar */}
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden">
        <ul className="mx-auto grid max-w-xl" style={{ gridTemplateColumns: `repeat(${tabs.length + (rest ? 1 : 0)}, minmax(0, 1fr))` }}>
          {tabs.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                className={({ isActive }) => clsx("relative flex min-h-16 flex-col items-center justify-center gap-1 text-[11px] font-medium", isActive ? "text-primary" : "text-muted")}
              >
                {({ isActive }) => (
                  <>
                    <span className={clsx("grid h-8 w-14 place-items-center rounded-full transition-colors", isActive && "bg-primary-soft")}>
                      <item.icon aria-hidden className={clsx("size-5", isActive && "stroke-[2.4]")} />
                    </span>
                    <span className="max-w-full truncate px-1">{item.label}</span>
                    {item.badge ? <span className="absolute right-[18%] top-1.5 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] leading-4 text-white">{item.badge}</span> : null}
                  </>
                )}
              </NavLink>
            </li>
          ))}
          {rest && (
            <li>
              <button onClick={() => setDrawer(true)} className="relative flex min-h-16 w-full flex-col items-center justify-center gap-1 text-[11px] font-medium text-muted">
                <span className="grid h-8 w-14 place-items-center rounded-full"><MoreHorizontal aria-hidden className="size-5" /></span>
                <span>{moreLabel}</span>
                {restBadge > 0 && <span className="absolute right-[18%] top-1.5 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] leading-4 text-white">{restBadge}</span>}
              </button>
            </li>
          )}
        </ul>
      </nav>

      <CommandPalette open={palette} onOpenChange={setPalette} commands={navCommands} placeholder={searchLabel} />
    </div>
  );
}

/* ------------------------------------------------------------ auth layout */

/** Sign-in screens: a brand panel beside the form on desktop, the form alone on phones. */
export function AuthLayout({ appName, panelTitle, panelText, points = [], children }: { appName: string; panelTitle: ReactNode; panelText?: ReactNode; points?: string[]; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-canvas lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="relative hidden overflow-hidden bg-brand-gradient p-12 lg:flex lg:flex-col">
        <Brand name={appName} tagline="Work-integrated learning" />
        <div className="my-auto max-w-lg animate-rise">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">{panelTitle}</h1>
          {panelText && <p className="mt-4 text-lg text-white/75">{panelText}</p>}
          {points.length > 0 && (
            <ul className="mt-8 flex flex-col gap-3">
              {points.map((p) => (
                <li key={p} className="flex items-start gap-3 text-white/90">
                  <span aria-hidden className="mt-1 grid size-5 shrink-0 place-items-center rounded-full bg-[#14b8a6]/30 ring-1 ring-[#5eead4]/50">
                    <svg viewBox="0 0 12 12" className="size-3"><path d="M2.5 6.5l2.2 2 4.8-5" fill="none" stroke="#99f6e4" strokeWidth="2" strokeLinecap="round" /></svg>
                  </span>
                  {p}
                </li>
              ))}
            </ul>
          )}
        </div>
        <svg aria-hidden className="pointer-events-none absolute -bottom-24 -right-24 size-[28rem] opacity-[0.07]" viewBox="0 0 200 200">
          {[90, 70, 50, 30].map((r) => <circle key={r} cx="100" cy="100" r={r} fill="none" stroke="white" strokeWidth="1.5" />)}
        </svg>
        <p className="text-sm text-white/50">POPIA compliant · Your data stays with your college</p>
      </aside>
      <main className="flex flex-col justify-center px-4 py-10 sm:px-10">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 lg:hidden"><span className="text-text"><Brand name={appName} /></span></div>
          {children}
        </div>
      </main>
    </div>
  );
}
