import { useTranslation } from "@assess/i18n";
import { Button, EmptyState } from "@assess/ui";
import { isRouteErrorResponse, useRouteError } from "react-router";

export function RouteError() {
  const { t } = useTranslation();
  const err = useRouteError();
  const notFound = isRouteErrorResponse(err) && err.status === 404;
  return (
    <div className="mx-auto max-w-xl p-4">
      <EmptyState title={notFound ? "We could not find that page" : t("common.errorTitle")} action={<Button onClick={() => window.location.assign("/")}>{"Go to Today"}</Button>} />
    </div>
  );
}
