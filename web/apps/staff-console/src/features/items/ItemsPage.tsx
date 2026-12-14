import { get, type Me } from "@assess/api-client";
import { Badge, Button, EmptyState, Input, PageHeader, Select, Skeleton } from "@assess/ui";
import { formatDate, human, num } from "@assess/utils";
import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { FilePlus2, Library, Search, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { auth } from "../../lib/auth";
import { Status } from "../../lib/ui";

export interface ItemRow {
  id: string; item_type: string; topic: string; outcome_code: string | null; cognitive_level: string; status: string;
  review_flag: string | null; updated_at: string; version: number; marks: string; difficulty_est: string | null; provenance: string;
  excerpt: string; subject_code: string; author_name: string; facility: number | null; discrimination: number | null; times_used: number;
}
interface Facets { topics: Array<{ value: string; count: number }>; outcomes: Array<{ value: string; count: number }>; statuses: Record<string, number> }
interface Worklist {
  mine: Array<{ id: string; topic: string; status: string; item_type: string; last_comment: string | null; last_decision: string | null; updated_at: string }>;
  to_review: Array<{ id: string; topic: string; item_type: string; author_name: string; updated_at: string }>;
}

export const TYPE_LABEL: Record<string, string> = {
  mcq_single: "Multiple choice", mcq_multi: "Multiple answer", true_false: "True or false", matching: "Matching", ordering: "Ordering",
  numeric: "Numeric", fill_blank: "Fill in the blanks", short: "Short answer", long: "Extended response", calculation: "Calculation", upload: "File upload",
};

const STATUSES = ["draft", "in_review", "approved", "in_use", "under_review", "retired"];

/** A-01: the item bank. Search and filter on the left, results on the right; the author's worklist on top. */
export function ItemsPage() {
  const me = auth((s) => s.me) as Me;
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const filters = {
    q: params.get("q") ?? "", subject_id: params.get("subject_id") ?? "", topic: params.get("topic") ?? "", status: params.get("status") ?? "",
    type: params.get("type") ?? "", cognitive_level: params.get("level") ?? "", sort: params.get("sort") ?? "updated",
  };
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); if (v) n.set(k, v); else n.delete(k); setParams(n, { replace: true }); };
  useEffect(() => { const t = setTimeout(() => { if (q !== filters.q) set("q", q); }, 300); return () => clearTimeout(t); }); // debounce search
  const facets = useQuery({ queryKey: ["items", "facets", filters.subject_id], queryFn: () => get<Facets>("/items/facets", { subject_id: filters.subject_id || undefined }) });
  const work = useQuery({ queryKey: ["items", "worklist"], queryFn: () => get<Worklist>("/items/worklist") });
  const list = useInfiniteQuery({
    queryKey: ["items", "search", filters],
    initialPageParam: "",
    queryFn: ({ pageParam }) => get<{ items: ItemRow[]; next_cursor: string | null; total: number }>("/items", { ...filters, cursor: pageParam || undefined, limit: 30 }),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  const total = list.data?.pages[0]?.total ?? 0;
  const mine = work.data?.mine ?? [];
  const toReview = work.data?.to_review ?? [];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Item bank"
        subtitle="Approved items are frozen. Editing one creates a new version that goes through review again."
        actions={<Button icon={<FilePlus2 aria-hidden className="size-4" />} onClick={() => nav("/items/new")}>New item</Button>}
      />

      {(mine.length > 0 || toReview.length > 0) && (
        <div className="grid gap-3 md:grid-cols-2">
          {mine.length > 0 && (
            <div className="rounded-[var(--radius-card)] border border-border bg-surface p-4">
              <p className="mb-2 text-sm font-semibold">Your drafts and returned items</p>
              <ul className="flex flex-col gap-1">
                {mine.slice(0, 4).map((i) => (
                  <li key={i.id}><Link to={`/items/${i.id}`} className="flex min-h-10 items-center gap-2 rounded-md px-2 hover:bg-surface-muted">
                    <span className="flex-1 truncate text-sm">{i.topic} · {TYPE_LABEL[i.item_type]}</span>
                    {i.last_decision === "changes_requested" ? <Badge tone="warning">Changes requested</Badge> : <Status value={i.status} />}
                  </Link></li>
                ))}
              </ul>
            </div>
          )}
          {toReview.length > 0 && (
            <div className="rounded-[var(--radius-card)] border border-primary/30 bg-primary-soft/50 p-4">
              <p className="mb-2 text-sm font-semibold">Waiting for your review</p>
              <ul className="flex flex-col gap-1">
                {toReview.slice(0, 4).map((i) => (
                  <li key={i.id}><Link to={`/items/${i.id}`} className="flex min-h-10 items-center gap-2 rounded-md px-2 hover:bg-surface">
                    <span className="flex-1 truncate text-sm">{i.topic} · {TYPE_LABEL[i.item_type]}</span>
                    <span className="text-xs text-muted">{i.author_name}</span>
                  </Link></li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside aria-label="Filters" className="flex flex-col gap-4 lg:sticky lg:top-20 lg:self-start">
          <label className="relative block">
            <span className="sr-only">Search items</span>
            <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search stems and keywords" className="pl-9" />
          </label>
          <Select aria-label="Subject" value={filters.subject_id} onChange={(e) => set("subject_id", e.target.value)}>
            <option value="">All my subjects</option>
            {me.subjects.map((s) => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}
          </Select>
          <div>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-subtle">Status</p>
            <div className="flex flex-wrap gap-1.5">
              {STATUSES.map((s) => {
                const n = facets.data?.statuses[s];
                const on = filters.status === s;
                return (
                  <button key={s} onClick={() => set("status", on ? "" : s)} aria-pressed={on}
                    className={`min-h-9 rounded-full border px-3 text-sm transition ${on ? "border-primary bg-primary text-on-primary" : "border-border bg-surface hover:border-border-strong"}`}>
                    {human(s)}{n ? <span className={`ml-1 tabular-nums ${on ? "opacity-80" : "text-subtle"}`}>{n}</span> : null}
                  </button>
                );
              })}
            </div>
          </div>
          <Select aria-label="Item type" value={filters.type} onChange={(e) => set("type", e.target.value)}>
            <option value="">Any item type</option>
            {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select aria-label="Cognitive level" value={filters.cognitive_level} onChange={(e) => set("level", e.target.value)}>
            <option value="">Any cognitive level</option>
            {["recall", "comprehension", "application", "analysis", "evaluation"].map((l) => <option key={l} value={l}>{human(l)}</option>)}
          </Select>
          <div>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-subtle">Topic</p>
            <ul className="flex max-h-72 flex-col overflow-y-auto">
              {facets.data?.topics.map((t) => (
                <li key={t.value}>
                  <button onClick={() => set("topic", filters.topic === t.value ? "" : t.value)} aria-pressed={filters.topic === t.value}
                    className={`flex min-h-9 w-full items-center justify-between rounded-md px-2 text-left text-sm ${filters.topic === t.value ? "bg-primary-soft font-medium text-primary" : "hover:bg-surface-muted"}`}>
                    <span className="truncate">{t.value}</span><span className="tabular-nums text-subtle">{t.count}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </aside>

        <section aria-label="Items" className="min-w-0">
          <div className="mb-3 flex items-center justify-between gap-2">
            <p className="text-sm text-muted" aria-live="polite">{list.isPending ? "Searching…" : `${total} item${total === 1 ? "" : "s"}`}</p>
            <Select aria-label="Sort" className="max-w-[13rem]" value={filters.sort} onChange={(e) => set("sort", e.target.value)}>
              <option value="updated">Recently changed</option><option value="topic">Topic</option><option value="status">Status</option>
              <option value="facility">Facility (hardest first)</option><option value="discrimination">Discrimination (weakest first)</option>
            </Select>
          </div>
          {list.isPending ? (
            <div className="flex flex-col gap-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
          ) : rows.length === 0 ? (
            <EmptyState icon={<Library aria-hidden className="size-8" />} title="No items match">Clear a filter, or write a new item for this topic.</EmptyState>
          ) : (
            <ul className="flex flex-col gap-2">
              {rows.map((r) => (
                <li key={r.id}>
                  <Link to={`/items/${r.id}`} className="group block rounded-[var(--radius-card)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] transition hover:border-border-strong hover:shadow-[var(--shadow-raised)]">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <span className="font-semibold text-text">{r.subject_code}</span>
                      <span>·</span><span>{TYPE_LABEL[r.item_type]}</span><span>·</span><span>{num(r.marks)} marks</span>
                      <span>·</span><span>{human(r.cognitive_level)}</span>
                      {r.provenance === "ai_draft" && <Badge tone="info"><Sparkles aria-hidden className="mr-1 inline size-3" />AI draft</Badge>}
                      {r.review_flag && <Badge tone="warning">Flagged</Badge>}
                      <span className="ml-auto"><Status value={r.status} /></span>
                    </div>
                    <p className="mt-2 line-clamp-2 text-[15px] leading-snug group-hover:text-text">{r.excerpt}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-subtle">
                      <span>{r.topic}{r.outcome_code ? ` · ${r.outcome_code}` : ""}</span>
                      <span>v{r.version} · {r.author_name} · {formatDate(r.updated_at)}</span>
                      {r.times_used > 0 && <span>Used {r.times_used}×</span>}
                      {r.facility !== null && <span>Facility {num(r.facility)}</span>}
                      {r.discrimination !== null && <span className={r.discrimination < 0.2 ? "font-semibold text-warning" : ""}>Discrimination {num(r.discrimination)}</span>}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {list.hasNextPage && (
            <div className="mt-4 flex justify-center">
              <Button variant="secondary" loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>Show more</Button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
