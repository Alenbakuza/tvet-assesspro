import { get, post, upload } from "@assess/api-client";
import { statusLabel, useTranslation } from "@assess/i18n";
import { Alert, Badge, Button, Card, Dialog, EmptyState, Field, PageHeader, ProgressRing, SectionCard, Textarea, Timeline, useToast } from "@assess/ui";
import { cx, formatDate, formatDateTime, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, MessageSquareWarning, Scale, Trophy, X } from "lucide-react";
import { useState } from "react";
import { message } from "../lib/errors";
import type { MyAppeal, MyResult } from "../lib/types";
import { QueryView } from "../lib/ui";

/** ST-03 released results with a section breakdown, and ST-04 queries and appeals with their progress. */
export function ResultsPage() {
  const { t } = useTranslation();
  const [appealing, setAppealing] = useState<MyResult | null>(null);
  const results = useQuery({ queryKey: ["me", "results"], queryFn: () => get<MyResult[]>("/me/results") });
  const appeals = useQuery({ queryKey: ["me", "appeals"], queryFn: () => get<MyAppeal[]>("/me/appeals") });
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("student.results")} subtitle={t("student.resultsIntro")} />
      <QueryView query={results}>{(list) => !list.length ? <EmptyState icon={<Trophy aria-hidden className="size-8" />} title={t("student.noResults")} /> : (
        <div className="grid gap-4 md:grid-cols-2">
          {[...list].sort((a, b) => b.released_at.localeCompare(a.released_at)).map((r) => <ResultCard key={r.id} r={r} onAppeal={() => setAppealing(r)} />)}
        </div>
      )}</QueryView>
      <SectionCard title={t("student.appeals")} icon={Scale}>
        <QueryView query={appeals}>{(list) => !list.length ? <p className="text-muted">You have not queried or appealed a result.</p> : (
          <ul className="flex flex-col gap-4">{list.map((a) => <AppealItem key={a.id} a={a} />)}</ul>
        )}</QueryView>
      </SectionCard>
      {appealing && <AppealDialog r={appealing} onClose={() => setAppealing(null)} />}
    </div>
  );
}

function ResultCard({ r, onAppeal }: { r: MyResult; onAppeal: () => void }) {
  const { t } = useTranslation();
  const pct = Number(r.percentage);
  const sections = Object.entries(r.components?.sections ?? {}).sort(([a], [b]) => a.localeCompare(b));
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex items-center gap-4">
        <ProgressRing value={pct} size={88} stroke={9} label={`${num(pct, 0)} percent`}><span className="text-xl font-semibold tabular-nums">{num(pct, 0)}%</span></ProgressRing>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">{r.subject_code} · {r.period_name}</p>
          <p className="font-semibold leading-snug">{r.subject_name}</p>
          <p className="text-sm text-muted">{r.assessment_name.split(" · ")[1] ?? human(r.kind)} · {Number(r.raw_marks)} / {Number(r.total_marks)}</p>
          <p className="mt-1 flex flex-wrap gap-1.5"><Badge tone={r.passed ? "success" : "warning"}>{r.passed ? t("student.passed") : t("student.notPassed")}</Badge>{r.symbol && <Badge>Symbol {r.symbol}</Badge>}</p>
        </div>
      </div>
      {sections.length > 0 && (
        <ul className="flex flex-col gap-1.5 border-t border-border pt-3 text-sm">
          {sections.map(([name, marks]) => <li key={name} className="flex justify-between"><span className="text-muted">{name}</span><span className="font-medium tabular-nums">{Number(marks)}</span></li>)}
        </ul>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-border pt-3">
        {r.appeal ? <span className="text-sm">Appeal <span className="font-mono">{r.appeal.reference}</span> · <Badge tone="info">{statusLabel(t, r.appeal.status)}</Badge></span>
          : r.can_appeal ? <><Button size="sm" variant="secondary" icon={<MessageSquareWarning aria-hidden className="size-4" />} onClick={onAppeal}>{t("student.appeal")}</Button>{r.appeal_until && <span className="text-xs text-subtle">{t("student.appealUntil", { date: formatDate(r.appeal_until) })}</span>}</>
          : <span className="text-xs text-subtle">Released {formatDate(r.released_at)}. The appeal window has closed.</span>}
      </div>
    </Card>
  );
}

const STEPS = ["submitted", "accepted", "remarking", "review", "decided"];

function AppealItem({ a }: { a: MyAppeal }) {
  const { t } = useTranslation();
  const at = (ev: string) => a.history.find((h) => h.event === ev || h.event.startsWith(ev))?.at;
  const idx = Math.max(0, STEPS.indexOf(a.status === "closed" ? "decided" : a.status));
  return (
    <li className="rounded-xl border border-border p-4">
      <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-sm text-muted">{a.reference}</span><Badge tone={a.status === "rejected" ? "warning" : a.outcome ? "success" : "info"}>{statusLabel(t, a.outcome ?? a.status)}</Badge>
        <span className="ml-auto text-xs text-subtle">{formatDateTime(a.submitted_at)}</span></div>
      <p className="mt-1 font-medium">{a.subject_name} · {a.kind === "query" ? "Question about my mark" : "Re-mark"}</p>
      <p className="mt-1 line-clamp-2 text-sm text-muted">{a.reason}</p>
      {a.status !== "rejected" && (
        <div className="mt-4"><Timeline items={STEPS.map((s, i) => ({ title: statusLabel(t, s === "submitted" ? "submitted_appeal" : s), meta: at(s) ? formatDateTime(at(s)!) : undefined, done: i < idx || (i === idx && !!a.outcome), current: i === idx && !a.outcome }))} /></div>
      )}
      {(a.final_marks || a.decision_note) && (
        <div className="mt-3 rounded-lg bg-surface-muted p-3 text-sm">
          {a.final_marks && <p className="font-medium">Mark {a.previous_marks ? `${Number(a.previous_marks)} → ` : ""}{Number(a.final_marks)} / {Number(a.total_marks)}</p>}
          {a.decision_note && <p className="mt-1 text-muted">{a.decision_note}</p>}
        </div>
      )}
    </li>
  );
}

function AppealDialog({ r, onClose }: { r: MyResult; onClose: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [kind, setKind] = useState<"query" | "appeal">("query");
  const [reason, setReason] = useState("");
  const [files, setFiles] = useState<Array<{ id: string; name: string }>>([]);
  const [uploading, setUploading] = useState(false);
  const [upErr, setUpErr] = useState<string | null>(null);
  const m = useMutation({
    mutationFn: () => post<{ reference: string }>("/me/appeals", { result_id: r.id, kind, reason, evidence_file_ids: files.map((f) => f.id) }, { idempotencyKey: `appeal-${r.id}-${kind}` }),
    onSuccess: (res) => { void qc.invalidateQueries({ queryKey: ["me"] }); toast(t("student.appealSent", { ref: res.reference }), "success"); onClose(); },
  });
  const addFile = async (f: File | undefined) => {
    if (!f) return;
    setUploading(true); setUpErr(null);
    try { const u = await upload(f, "evidence"); setFiles((x) => [...x, { id: u.file_id, name: f.name }]); } catch (e) { setUpErr(message(e)); } finally { setUploading(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("student.appealTitle")} description={`${r.subject_name} · ${Number(r.raw_marks)} / ${Number(r.total_marks)}`}
      footer={<><Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button loading={m.isPending} disabled={reason.trim().length < 20} onClick={() => m.mutate()}>{t("student.appealSend")}</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <fieldset><legend className="mb-2 text-sm font-medium">{t("student.appealKind")}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {([["query", t("student.kindQuery"), "Free. A lecturer checks the addition and explains the mark."], ["appeal", t("student.kindAppeal"), "A different marker marks the script again. Your mark can go up or down."]] as const).map(([k, label, hint]) => (
              <label key={k} className={cx("flex cursor-pointer flex-col gap-1 rounded-lg border-2 p-3", kind === k ? "border-primary bg-primary-soft" : "border-border")}>
                <span className="flex items-center gap-2 font-medium"><input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} className="accent-[var(--color-primary)]" />{label}</span>
                <span className="text-xs text-muted">{hint}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <Field label={t("student.appealReason")} hint={t("student.appealReasonHint")}>{(f) => <Textarea {...f} rows={5} value={reason} maxLength={4000} onChange={(e) => setReason(e.target.value)} />}</Field>
        <div>
          <p className="mb-2 text-sm font-medium">Supporting documents (optional)</p>
          <ul className="mb-2 flex flex-col gap-1">{files.map((f) => <li key={f.id} className="flex items-center gap-2 text-sm"><FileUp aria-hidden className="size-4 text-subtle" />{f.name}<button type="button" aria-label={`Remove ${f.name}`} className="ml-auto grid size-8 place-items-center rounded hover:bg-surface-muted" onClick={() => setFiles((x) => x.filter((y) => y.id !== f.id))}><X aria-hidden className="size-4" /></button></li>)}</ul>
          {files.length < 5 && <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[var(--radius-control)] border border-dashed border-border-strong px-4 text-sm font-medium hover:bg-surface-muted">
            <FileUp aria-hidden className="size-4" />{uploading ? "Uploading…" : "Add a file"}<input type="file" className="sr-only" accept=".pdf,image/*" onChange={(e) => void addFile(e.target.files?.[0])} /></label>}
          {upErr && <p className="mt-1 text-sm text-danger">{upErr}</p>}
        </div>
      </div>
    </Dialog>
  );
}
