import { get, post } from "@assess/api-client";
import { useTranslation } from "@assess/i18n";
import { Button, EmptyState, PageHeader } from "@assess/ui";
import { cx, relative } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellOff, ChevronRight } from "lucide-react";
import { Link } from "react-router";
import type { Notice } from "../lib/types";
import { QueryView } from "../lib/ui";

export function NotificationsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["me", "notifications"], queryFn: () => get<{ items: Notice[]; unread: number }>("/me/notifications") });
  const read = useMutation({ mutationFn: () => post("/me/notifications/read-all"), onSuccess: () => void qc.invalidateQueries({ queryKey: ["me", "notifications"] }) });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("student.notifications")} actions={!!q.data?.unread && <Button variant="secondary" size="sm" loading={read.isPending} onClick={() => read.mutate()}>Mark all as read</Button>} />
      <QueryView query={q}>{(d) => !d.items.length ? <EmptyState icon={<BellOff aria-hidden className="size-8" />} title="No notifications" /> : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface">
          {d.items.map((n) => {
            const body = <><span className={cx("mt-2 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-highlight")} /><span className="min-w-0 flex-1"><span className={cx("block", !n.read_at && "font-medium")}>{n.text}</span><span className="text-xs text-subtle">{relative(n.created_at)}</span></span>{n.link && <ChevronRight aria-hidden className="mt-1 size-4 text-subtle" />}</>;
            return <li key={n.id}>{n.link ? <Link to={n.link} className="flex gap-3 px-4 py-3 hover:bg-surface-muted">{body}</Link> : <div className="flex gap-3 px-4 py-3">{body}</div>}</li>;
          })}
        </ul>
      )}</QueryView>
    </div>
  );
}
