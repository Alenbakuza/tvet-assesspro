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
