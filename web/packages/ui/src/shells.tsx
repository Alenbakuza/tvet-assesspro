import { clsx } from "clsx";
import type { LucideIcon } from "lucide-react";
import { Menu, WifiOff, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  badge?: number;
  end?: boolean;
}

function SkipLink({ label }: { label: string }) {
  return (
    <a href="#main" className="sr-only z-50 rounded bg-surface px-4 py-2 focus:not-sr-only focus:fixed focus:left-2 focus:top-2">
      {label}
    </a>
  );
}

export function useOnline(): boolean {
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

/**
 * Student and employer layout (spec 9.2): one column up to 480 px, a top bar, and a bottom
 * navigation of at most five items with 44 px targets.
 */
export function MobileShell({
  title,
  nav,
  topRight,
  banner,
  children,
  skipLabel,
  offlineLabel,
}: {
  title: ReactNode;
  nav: NavItem[];
  topRight?: ReactNode;
  banner?: ReactNode;
  children: ReactNode;
  skipLabel: string;
  offlineLabel: string;
}) {
  if (nav.length > 5) throw new Error("MobileShell supports at most 5 navigation items (spec 9.2)");
  const online = useOnline();
  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-canvas">
      <SkipLink label={skipLabel} />
      <header className="sticky top-0 z-30 flex min-h-14 items-center justify-between gap-2 border-b border-border bg-surface px-4">
        <div className="truncate text-base font-semibold">{title}</div>
        <div className="flex items-center gap-1">{topRight}</div>
      </header>
      {!online && (
        <div role="status" className="flex items-start gap-2 bg-warning-soft px-4 py-2 text-sm text-warning">
          <WifiOff aria-hidden className="mt-0.5 size-4 shrink-0" />
          <span className="text-text">{offlineLabel}</span>
        </div>
      )}
      {banner}
      <main id="main" tabIndex={-1} className="flex-1 px-4 pb-24 pt-4 outline-none">
        {children}
      </main>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 mx-auto max-w-[480px] border-t border-border bg-surface pb-[env(safe-area-inset-bottom)]">
        <ul className="grid" style={{ gridTemplateColumns: `repeat(${nav.length}, minmax(0, 1fr))` }}>
          {nav.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  clsx("relative flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs font-medium",
                    isActive ? "text-primary" : "text-muted hover:text-text")
                }
              >
                {({ isActive }) => (
                  <>
                    <item.icon aria-hidden className={clsx("size-5", isActive && "stroke-[2.5]")} />
                    <span>{item.label}</span>
                    {item.badge ? (
                      <span className="absolute right-[22%] top-1.5 min-w-4 rounded-full bg-danger px-1 text-[10px] leading-4 text-white">{item.badge}</span>
                    ) : null}
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

/** Staff console layout (spec 9.2): left navigation, top bar, content up to 1440 px, Inter. */
export function ConsoleShell({
  brand,
  nav,
  topRight,
  children,
  skipLabel,
}: {
  brand: ReactNode;
  nav: Array<{ heading?: string; items: NavItem[] }>;
  topRight?: ReactNode;
  children: ReactNode;
  skipLabel: string;
}) {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  const navList = (
    <nav aria-label="Main" className="flex flex-col gap-4 p-3">
      {nav.map((group, gi) => (
        <div key={gi}>
          {group.heading && <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-subtle">{group.heading}</p>}
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    clsx("flex min-h-10 items-center gap-3 rounded-md px-3 text-sm font-medium",
                      isActive ? "bg-primary-soft text-primary" : "text-muted hover:bg-surface-muted hover:text-text")
                  }
                >
                  <item.icon aria-hidden className="size-4 shrink-0" />
                  <span className="flex-1 truncate">{item.label}</span>
                  {item.badge ? <span className="rounded-full bg-danger px-1.5 text-xs text-white">{item.badge}</span> : null}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
  return (
    <div className="flex min-h-dvh bg-canvas" style={{ fontFamily: "var(--font-console)" }}>
      <SkipLink label={skipLabel} />
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 overflow-y-auto border-r border-border bg-surface lg:block">
        <div className="flex h-14 items-center border-b border-border px-5 font-semibold">{brand}</div>
        {navList}
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-surface shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-border px-4 font-semibold">
              {brand}
              <button className="inline-flex size-11 items-center justify-center" aria-label="Close navigation" onClick={() => setOpen(false)}>
                <X aria-hidden className="size-5" />
              </button>
            </div>
            {navList}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-border bg-surface px-4">
          <button className="inline-flex size-11 items-center justify-center lg:hidden" aria-label="Open navigation" onClick={() => setOpen(true)}>
            <Menu aria-hidden className="size-5" />
          </button>
          <div className="flex-1" />
          <div className="flex items-center gap-2">{topRight}</div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1440px] flex-1 p-4 outline-none md:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
