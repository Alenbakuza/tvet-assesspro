import { Badge, type Tone } from "@assess/ui";
import { human } from "@assess/utils";
import { useTranslation } from "@assess/i18n";
import { ErrorState, Spinner } from "@assess/ui";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

/** Loading and error states for a query, so every screen handles them the same way (spec 9.8). */
export function QueryView<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  const { t } = useTranslation();
  if (query.isPending) return <Spinner label={t("common.loading")} />;
  if (query.isError) return <ErrorState error={query.error} title={t("common.errorTitle")} retryLabel={t("common.retry")} onRetry={() => void query.refetch()} />;
  return <>{children(query.data)}</>;
}

const TONES: Record<string, Tone> = {
  approved: "success", released: "success", done: "success", completed: "success", submitted: "success", resolved: "success", active: "success",
  present: "success", in_use: "info", moderated: "success", acknowledged: "success", decided: "success", closed: "neutral", marked: "success",
  in_review: "info", in_moderation: "info", scheduled: "info", in_progress: "info", in_marking: "info", started: "info", open: "info",
  writing: "info", marking: "info", hod_approved: "info", compared: "info", moderation: "info", remarking: "info", investigating: "warning",
  draft: "neutral", planned: "neutral", not_started: "neutral", entered: "neutral", assigned: "neutral", queued: "neutral", retired: "neutral",
  paper_in_progress: "neutral", written: "info",
  changes_required: "warning", paused: "warning", under_review: "warning", pending: "warning", held: "warning", offline: "warning", hearing: "warning",
  locked: "danger", absent: "danger", failed: "danger", rejected: "danger", cancelled: "danger", withdrawn: "neutral", expired: "neutral",
};

/** Status chip with a colour that means the same thing on every screen. */
export function Status({ value, label }: { value: string | null | undefined; label?: string }) {
  if (!value) return null;
  return <Badge tone={TONES[value] ?? "neutral"}>{label ?? human(value)}</Badge>;
}
