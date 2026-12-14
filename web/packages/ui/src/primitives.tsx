import { clsx } from "clsx";
import { Loader2 } from "lucide-react";
import { forwardRef, useId, type ButtonHTMLAttributes, type HTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const variants: Record<Variant, string> = {
  primary: "bg-primary text-on-primary hover:bg-primary-hover border border-transparent shadow-sm shadow-primary/20 hover:shadow-md hover:shadow-primary/25",
  secondary: "bg-surface text-text border border-border hover:border-border-strong hover:bg-surface-muted shadow-sm",
  ghost: "bg-transparent text-primary border border-transparent hover:bg-primary-soft",
  danger: "bg-danger text-white border border-transparent hover:opacity-90",
};
const sizes: Record<Size, string> = {
  sm: "min-h-9 px-3 text-sm",
  md: "min-h-11 px-4 text-base", // 44 px touch target (spec 9.2)
  lg: "min-h-12 px-5 text-base w-full",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", loading = false, icon, className, children, disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-[var(--radius-control)] font-medium transition-[background-color,border-color,color,transform,box-shadow] duration-200 enabled:hover:-translate-y-px enabled:active:translate-y-0 enabled:active:scale-[0.98]",
        "disabled:cursor-not-allowed disabled:opacity-55",
        variants[variant],
        sizes[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 aria-hidden className="size-4 animate-spin" /> : icon}
      {children}
    </button>
  );
});

export function Card({ className, children, as: Tag = "section", ...rest }: { className?: string; children: ReactNode; as?: "section" | "div" | "article" | "li" } & HTMLAttributes<HTMLElement>) {
  return (
    <Tag className={clsx("rounded-[var(--radius-card)] border border-border bg-surface p-4 shadow-[var(--shadow-card)]", className)} {...rest}>
      {children}
    </Tag>
  );
}

export function PageHeader({ title, subtitle, actions, back }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; back?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-start justify-between gap-3 animate-rise">
      <div className="min-w-0">
        {back}
        <h1 className="text-xl font-semibold leading-tight tracking-tight text-text md:text-[1.7rem]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

interface FieldProps {
  label: ReactNode;
  hint?: ReactNode;
  error?: string | undefined;
  required?: boolean;
  children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean; required?: boolean }) => ReactNode;
  className?: string;
}

/** Label, hint and error wired to the control with ids so screen readers announce them (WCAG 1.3.1, 3.3.1). */
export function Field({ label, hint, error, required, children, className }: FieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-err` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(" ") || undefined;
  return (
    <div className={clsx("flex flex-col gap-1", className)}>
      <label htmlFor={id} className="text-sm font-medium text-text">
        {label}
        {required && <span aria-hidden className="text-danger"> *</span>}
      </label>
      {hint && (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {children({ id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined, required })}
      {error && (
        <p id={errId} role="alert" className="text-sm font-medium text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

const control =
  "w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-3 text-base text-text placeholder:text-subtle aria-[invalid=true]:border-danger disabled:bg-surface-muted";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...rest }, ref) {
  return <input ref={ref} className={clsx(control, "min-h-11", className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, rows = 4, ...rest }, ref) {
  return <textarea ref={ref} rows={rows} className={clsx(control, "py-2", className)} {...rest} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...rest }, ref) {
  return (
    <select ref={ref} className={clsx(control, "min-h-11", className)} {...rest}>
      {children}
    </select>
  );
});

export const Checkbox = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { label: ReactNode }>(function Checkbox({ label, className, ...rest }, ref) {
  return (
    <label className={clsx("flex min-h-11 cursor-pointer items-start gap-3 py-2 text-base", className)}>
      <input ref={ref} type="checkbox" className="mt-1 size-5 shrink-0 accent-[var(--color-primary)]" {...rest} />
      <span>{label}</span>
    </label>
  );
});

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";
const tones: Record<Tone, string> = {
  neutral: "bg-surface-sunken text-muted",
  info: "bg-info-soft text-info",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger",
};

export function Badge({ tone = "neutral", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={clsx("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold", tones[tone], className)}>{children}</span>;
}

const STATUS_TONES: Record<string, Tone> = {
  approved: "success", accredited: "success", active: "success", accepted: "success", signed: "success", ready: "success",
  completed: "success", published: "success", confirmed: "success", resolved: "success", eligible: "success",
  submitted: "info", shortlisted: "info", interview: "info", offered: "info", in_review: "info", sent: "info", queued: "info",
  validating: "info", proposed: "info", reviewing: "info", open: "info",
  returned: "warning", escalated: "warning", conditional: "warning", pending: "warning", not_yet: "warning", draft: "neutral",
  rejected: "danger", declined: "danger", failed: "danger", suspended: "danger", terminated: "danger", expired: "danger",
  ineligible: "danger", lapsed: "neutral", withdrawn: "neutral", closed: "neutral", not_selected: "neutral", locked: "neutral",
  critical: "danger", warning: "warning", info: "info",
};

export function StatusBadge({ status, label }: { status: string; label: string }) {
  return <Badge tone={STATUS_TONES[status] ?? "neutral"}>{label}</Badge>;
}

export function Alert({ tone = "info", title, children, action }: { tone?: Exclude<Tone, "neutral">; title?: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={clsx("rounded-[var(--radius-control)] border-l-4 p-3 text-sm", tones[tone], {
      "border-info": tone === "info", "border-success": tone === "success", "border-warning": tone === "warning", "border-danger": tone === "danger",
    })}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className="text-text">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 p-6 text-muted">
      <Loader2 aria-hidden className="size-5 animate-spin" />
      <span>{label}</span>
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={clsx("animate-pulse rounded-md bg-surface-sunken", className)} />;
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-[var(--radius-card)] border border-dashed border-border p-8 text-center">
      {icon && <div className="text-subtle">{icon}</div>}
      <p className="font-medium text-text">{title}</p>
      {children && <div className="max-w-prose text-sm text-muted">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ProgressBar({ value, label }: { value: number; label: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <div>
      <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v)} aria-label={label} className="h-3 w-full overflow-hidden rounded-full bg-surface-sunken">
        <div className="h-full rounded-full bg-gradient-to-r from-primary to-accent transition-[width] duration-700" style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}

export function Stat({ label, value, hint, tone }: { label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: Tone }) {
  return (
    <Card className="flex flex-col gap-1">
      <span className="text-sm text-muted">{label}</span>
      <span className={clsx("text-2xl font-semibold tabular-nums", tone === "danger" && "text-danger", tone === "warning" && "text-warning")}>{value}</span>
      {hint && <span className="text-xs text-subtle">{hint}</span>}
    </Card>
  );
}

export function DescriptionList({ items }: { items: Array<[ReactNode, ReactNode]> }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map(([k, v], i) => (
        <div key={i} className="min-w-0">
          <dt className="text-sm text-muted">{k}</dt>
          <dd className="break-words font-medium text-text">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function VisuallyHidden({ children }: { children: ReactNode }) {
  return <span className="sr-only">{children}</span>;
}

/** Error panel for failed queries: shows the API's plain-language detail and a retry button. */
export function ErrorState({ error, onRetry, title, retryLabel }: { error: unknown; onRetry?: () => void; title: string; retryLabel: string }) {
  const message = error && typeof error === "object" && "message" in error ? String((error as { message: unknown }).message) : null;
  const status = error && typeof error === "object" && "status" in error ? Number((error as { status: unknown }).status) : null;
  return (
    <Alert tone={status === 403 ? "warning" : "danger"} title={title} action={onRetry && status !== 403 && status !== 404 ? (
      <Button size="sm" variant="secondary" onClick={onRetry}>{retryLabel}</Button>
    ) : undefined}>
      {message}
    </Alert>
  );
}
