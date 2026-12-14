import { get, isApiError, post, type Me } from "@assess/api-client";
import { LOCALES, changeLocale, currentLocale, useTranslation, type Locale } from "@assess/i18n";
import { Alert, AuthLayout, Avatar, Button, Card, Spinner } from "@assess/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Languages, LogOut } from "lucide-react";
import { useState, type ReactNode } from "react";
import { establishSession, type AuthStore } from "./store";
import { oidcConfigFromEnv, startOidcLogin } from "./oidc";

interface DevUser {
  id: string;
  name: string;
  kind: "staff" | "student";
  roles?: string[];
  programme?: string;
  department?: string | null;
  student_no?: string;
}

/**
 * Local sign-in picker backed by /dev/* (only served outside production). Lets a reviewer try
 * every role without an identity provider. Hidden when VITE_OIDC_ISSUER is set.
 */
export function DevSignIn({ store, kinds, title, intro, panel }: { store: AuthStore; kinds: Array<DevUser["kind"]>; title: string; intro?: ReactNode; panel?: { title: ReactNode; text?: ReactNode; points?: string[] } }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const oidc = oidcConfigFromEnv(import.meta.env as Record<string, string | undefined>);
  const users = useQuery({
    queryKey: ["dev-users", "all", {}],
    queryFn: () => get<{ staff: DevUser[]; students: DevUser[] }>("/dev/users"),
    enabled: !oidc,
    retry: false,
  });
  const expired = store((s) => s.expired);

  const choose = async (u: DevUser) => {
    setBusy(u.id);
    setError(null);
    try {
      const { access_token } = await post<{ access_token: string }>("/dev/token", { person_id: u.id, kind: u.kind });
      qc.clear();
      await establishSession(store, access_token);
    } catch (e) {
      setError(isApiError(e) ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const list: DevUser[] = users.data
    ? [...(kinds.includes("staff") ? users.data.staff : []), ...(kinds.includes("student") ? users.data.students : [])]
    : [];

  return (
    <AuthLayout appName={t("common.appName")} panelTitle={panel?.title ?? t("common.tagline")} panelText={panel?.text} points={panel?.points}>
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {intro && <div className="mt-1 text-muted">{intro}</div>}
      </div>
      {expired && <Alert tone="warning">{t("auth.sessionExpired")}</Alert>}
      {oidc ? (
        <Button size="lg" onClick={() => void startOidcLogin(oidc)}>{t("auth.sso")}</Button>
      ) : (
        <Card>
          <h2 className="font-semibold">{t("auth.devTitle")}</h2>
          <p className="mb-3 text-sm text-muted">{t("auth.devHelp")}</p>
          {users.isLoading && <Spinner label={t("common.loading")} />}
          {users.isError && <Alert tone="danger">{isApiError(users.error) ? users.error.message : t("common.errorTitle")}</Alert>}
          {error && <Alert tone="danger">{error}</Alert>}
          <ul className="flex flex-col divide-y divide-border">
            {list.map((u) => (
              <li key={u.id}>
                <button
                  className="flex min-h-14 w-full items-center justify-between gap-3 rounded-lg px-2 py-2 text-left transition hover:bg-surface-muted disabled:opacity-60"
                  onClick={() => void choose(u)}
                  disabled={busy !== null}
                >
                  <Avatar name={u.name} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{u.name}</span>
                    <span className="block truncate text-sm text-muted">
                      {u.kind === "student"
                        ? [u.student_no, u.programme].filter(Boolean).join(" · ")
                        : [u.roles?.map((r) => r.replace(/_/g, " ")).join(", "), u.department].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  {busy === u.id && <span className="text-sm text-muted">{t("common.loading")}</span>}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
    </AuthLayout>
  );
}

/** Renders children only with a session; otherwise the sign-in screen supplied by the app. */
export function RequireAuth({ store, signIn, children }: { store: AuthStore; signIn: ReactNode; children: ReactNode }) {
  const token = store((s) => s.token);
  const me = store((s) => s.me);
  if (!token || !me) return <>{signIn}</>;
  return <>{children}</>;
}

export function useMe(store: AuthStore): Me {
  const me = store((s) => s.me);
  if (!me) throw new Error("useMe called outside RequireAuth");
  return me;
}

export function LanguageSwitcher({ compact = false }: { compact?: boolean }) {
  const { t, i18n } = useTranslation();
  const value = (i18n.language as Locale) || currentLocale();
  return (
    <label className="inline-flex items-center gap-1 text-sm">
      <Languages aria-hidden className={compact ? "hidden size-4 text-muted sm:block" : "size-4 text-muted"} />
      <span className={compact ? "sr-only" : "text-muted"}>{t("common.language")}</span>
      <select
        className={compact ? "h-9 max-w-[6.5rem] rounded-full border border-border bg-surface px-2 text-xs" : "min-h-11 rounded-md border border-border bg-surface px-2 text-sm"}
        value={value}
        onChange={(e) => void changeLocale(e.target.value as Locale)}
      >
        {LOCALES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function SignOutButton({ store, compact = false, indexedDBCleanup, className }: { store: AuthStore; compact?: boolean; indexedDBCleanup?: () => Promise<void>; className?: string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return (
    <button
      className={className ?? "inline-flex min-h-11 items-center gap-2 rounded-md px-3 text-sm text-muted hover:bg-surface-muted hover:text-text"}
      onClick={() => {
        store.getState().signOut();
        qc.clear();
        // Remove cached API responses so the next person on this device cannot read them offline.
        if ("caches" in window) void caches.delete("assess-api");
        void indexedDBCleanup?.();
      }}
    >
      <LogOut aria-hidden className="size-4" />
      <span className={compact ? "sr-only" : undefined}>{t("common.signOut")}</span>
    </button>
  );
}
