import { clsx } from "clsx";
import type { LucideIcon } from "lucide-react";
import { TrendingDown, TrendingUp } from "lucide-react";
import { useId, type ReactNode } from "react";

/* Lightweight SVG visuals for the student and employer apps, so phones do not download a
 * chart library. Every visual has a text equivalent (aria-label or a visible value). */

export function ProgressRing({ value, size = 132, stroke = 12, label, children, tone = "brand" }: { value: number; size?: number; stroke?: number; label: string; children?: ReactNode; tone?: "brand" | "light" }) {
  const id = useId();
  const v = Math.max(0, Math.min(100, value));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative inline-grid place-items-center" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${Math.round(v)}%`}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={tone === "light" ? "#fdba74" : "var(--color-accent)"} />
            <stop offset="100%" stopColor={tone === "light" ? "#5eead4" : "var(--color-primary)"} />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} className={tone === "light" ? "stroke-white/20" : "stroke-surface-sunken"} />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke={`url(#${id})`} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} style={{ transition: "stroke-dashoffset 900ms cubic-bezier(.2,.8,.2,1)" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">{children}</div>
    </div>
  );
}

export function Sparkline({ values, width = 120, height = 36, className, label }: { values: number[]; width?: number; height?: number; className?: string; label?: string }) {
  const id = useId();
  if (values.length < 2) return null;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const step = width / (values.length - 1);
  const pts = values.map((v, i) => [i * step, height - 3 - ((v - min) / (max - min || 1)) * (height - 6)] as const);
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  return (
    <svg width={width} height={height} className={clsx("overflow-visible", className)} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="currentColor" stopOpacity="0.25" />
          <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${d} L${width},${height} L0,${height} Z`} fill={`url(#${id})`} />
      <path d={d} fill="none" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={pts.at(-1)![0]} cy={pts.at(-1)![1]} r={3} fill="currentColor" />
    </svg>
  );
}

/** Vertical bars with labels underneath and an optional target line (for example 40 h a week). */
export function BarChart({ data, target, height = 160, unit = "", label }: { data: Array<{ label: string; value: number; muted?: boolean }>; target?: number; height?: number; unit?: string; label: string }) {
  const max = Math.max(target ?? 0, ...data.map((d) => d.value), 1) * 1.1;
  return (
    <figure className="w-full" aria-label={label}>
      <div className="relative flex items-end gap-2" style={{ height }}>
        {target !== undefined && (
          <div className="pointer-events-none absolute inset-x-0 border-t border-dashed border-border-strong" style={{ bottom: `${(target / max) * 100}%` }}>
            <span className="absolute -top-5 right-0 rounded bg-surface px-1 text-[10px] text-subtle">target {target}{unit}</span>
          </div>
        )}
        {data.map((d, i) => (
          <div key={i} className="group relative flex h-full flex-1 flex-col justify-end">
            <span className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-6 rounded bg-text px-1.5 py-0.5 text-[11px] text-canvas opacity-0 transition-opacity group-hover:opacity-100" style={{ bottom: `${(d.value / max) * 100}%` }}>
              {d.value}{unit}
            </span>
            <div
              className={clsx("w-full rounded-t-md transition-[height] duration-700", d.muted ? "bg-surface-sunken" : "bg-gradient-to-t from-primary to-accent")}
              style={{ height: `${Math.max(2, (d.value / max) * 100)}%` }}
            />
          </div>
        ))}
      </div>
      <div className="mt-2 flex gap-2">
        {data.map((d, i) => <span key={i} className="flex-1 truncate text-center text-[11px] text-subtle">{d.label}</span>)}
      </div>
      <figcaption className="sr-only">{label}: {data.map((d) => `${d.label} ${d.value}${unit}`).join(", ")}</figcaption>
    </figure>
  );
}

/** Horizontal funnel, for example applied → shortlisted → interview → offer → placed. */
export function Funnel({ steps, label }: { steps: Array<{ label: string; value: number }>; label: string }) {
  const max = Math.max(...steps.map((s) => s.value), 1);
  return (
    <ol className="flex flex-col gap-2" aria-label={label}>
      {steps.map((s, i) => (
        <li key={s.label} className="grid grid-cols-[7.5rem_1fr_2.5rem] items-center gap-3 text-sm">
          <span className="truncate text-muted">{s.label}</span>
          <span className="h-7 overflow-hidden rounded-md bg-surface-sunken">
            <span className="block h-full rounded-md transition-[width] duration-700" style={{ width: `${Math.max(3, (s.value / max) * 100)}%`, background: `color-mix(in oklab, var(--color-primary) ${100 - i * 14}%, var(--color-accent))` }} />
          </span>
          <span className="text-right font-semibold tabular-nums">{s.value}</span>
        </li>
      ))}
    </ol>
  );
}

export function KpiCard({ icon: Icon, label, value, hint, trend, spark, tone = "primary", onClick }: {
  icon: LucideIcon; label: ReactNode; value: ReactNode; hint?: ReactNode; trend?: number; spark?: number[];
  tone?: "primary" | "accent" | "warning" | "danger" | "success"; onClick?: () => void;
}) {
  const toneClass = { primary: "bg-primary-soft text-primary", accent: "bg-accent-soft text-accent", warning: "bg-warning-soft text-warning", danger: "bg-danger-soft text-danger", success: "bg-success-soft text-success" }[tone];
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      className={clsx("flex w-full flex-col gap-3 rounded-[var(--radius-card)] border border-border bg-surface p-4 text-left shadow-[var(--shadow-card)] animate-rise", onClick && "transition hover:-translate-y-0.5 hover:border-border-strong hover:shadow-[var(--shadow-raised)]")}
    >
      <div className="flex items-start justify-between gap-2">
        <span className={clsx("grid size-10 place-items-center rounded-xl", toneClass)}><Icon aria-hidden className="size-5" /></span>
        {spark && <span className={clsx("mt-1", toneClass.split(" ")[1])}><Sparkline values={spark} width={84} height={30} /></span>}
      </div>
      <div>
        <p className="text-sm text-muted">{label}</p>
        <p className="mt-0.5 text-2xl font-semibold tracking-tight tabular-nums">{value}</p>
      </div>
      {(hint || trend !== undefined) && (
        <p className="flex items-center gap-1.5 text-xs text-subtle">
          {trend !== undefined && (
            <span className={clsx("inline-flex items-center gap-0.5 font-semibold", trend >= 0 ? "text-success" : "text-danger")}>
              {trend >= 0 ? <TrendingUp aria-hidden className="size-3.5" /> : <TrendingDown aria-hidden className="size-3.5" />}{Math.abs(trend)}%
            </span>
          )}
          {hint}
        </p>
      )}
    </Tag>
  );
}

/** Gradient banner that opens each dashboard. */
export function Hero({ eyebrow, title, subtitle, actions, aside, className }: { eyebrow?: ReactNode; title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; aside?: ReactNode; className?: string }) {
  return (
    <section className={clsx("relative overflow-hidden rounded-2xl bg-brand-gradient p-5 shadow-[var(--shadow-raised)] animate-rise md:p-7", className)}>
      <svg aria-hidden className="pointer-events-none absolute -right-10 -top-10 size-64 opacity-[0.08]" viewBox="0 0 200 200">
        <circle cx="100" cy="100" r="90" fill="none" stroke="white" strokeWidth="2" />
        <circle cx="100" cy="100" r="60" fill="none" stroke="white" strokeWidth="2" />
        <circle cx="100" cy="100" r="30" fill="none" stroke="white" strokeWidth="2" />
      </svg>
      <div className="relative flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          {eyebrow && <p className="text-sm font-medium text-white/70">{eyebrow}</p>}
          <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-3xl">{title}</h1>
          {subtitle && <div className="mt-2 max-w-2xl text-sm text-white/80 md:text-base">{subtitle}</div>}
          {actions && <div className="mt-4 flex flex-wrap gap-2">{actions}</div>}
        </div>
        {aside && <div className="shrink-0">{aside}</div>}
      </div>
    </section>
  );
}

/** Light button for use on the hero gradient. */
export function HeroButton({ children, onClick, href, icon }: { children: ReactNode; onClick?: () => void; href?: string; icon?: ReactNode }) {
  const cls = "inline-flex min-h-11 items-center gap-2 rounded-full bg-white px-4 text-sm font-semibold text-[#0f172a] shadow hover:bg-white/90";
  return href ? <a className={cls} href={href}>{icon}{children}</a> : <button type="button" className={cls} onClick={onClick}>{icon}{children}</button>;
}

export function SectionCard({ title, action, children, className, icon: Icon }: { title: ReactNode; action?: ReactNode; children: ReactNode; className?: string; icon?: LucideIcon }) {
  return (
    <section className={clsx("flex flex-col rounded-[var(--radius-card)] border border-border bg-surface shadow-[var(--shadow-card)] animate-rise", className)}>
      <header className="flex min-h-14 items-center justify-between gap-2 border-b border-border px-4">
        <h2 className="flex items-center gap-2 font-semibold tracking-tight">{Icon && <Icon aria-hidden className="size-4 text-primary" />}{title}</h2>
        {action}
      </header>
      <div className="flex-1 p-4">{children}</div>
    </section>
  );
}

export function Timeline({ items }: { items: Array<{ title: ReactNode; meta?: ReactNode; done?: boolean; current?: boolean }> }) {
  return (
    <ol className="relative flex flex-col gap-4">
      {items.map((it, i) => (
        <li key={i} className="relative flex gap-3">
          {i < items.length - 1 && <span aria-hidden className="absolute left-[11px] top-6 h-[calc(100%-4px)] w-0.5 bg-border" />}
          <span aria-hidden className={clsx("relative z-10 mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border-2", it.done ? "border-success bg-success" : it.current ? "border-primary bg-surface" : "border-border bg-surface")}>
            {it.done ? <svg viewBox="0 0 12 12" className="size-3 text-white"><path d="M2.5 6.5l2.2 2 4.8-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg> : it.current ? <span className="size-2 rounded-full bg-primary" /> : null}
          </span>
          <div className="min-w-0">
            <p className={clsx("text-sm font-medium", !it.done && !it.current && "text-muted")}>{it.title}</p>
            {it.meta && <p className="text-xs text-subtle">{it.meta}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}

const AVATAR_TONES = ["#0f766e", "#0369a1", "#7c3aed", "#c2410c", "#be123c", "#15803d", "#334155"];

export function Avatar({ name, size = 36 }: { name: string; size?: number }) {
  const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("");
  const tone = AVATAR_TONES[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % AVATAR_TONES.length];
  return (
    <span aria-hidden className="grid shrink-0 place-items-center rounded-full font-semibold text-white" style={{ width: size, height: size, background: tone, fontSize: size * 0.38 }}>
      {initials}
    </span>
  );
}
