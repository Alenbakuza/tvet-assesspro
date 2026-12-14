import { get, post, put } from "@assess/api-client";
import { Alert, Badge, Button, Card, Checkbox, DescriptionList, Dialog, EmptyState, Field, Input, PageHeader, SectionCard, Select, useToast } from "@assess/ui";
import { cx, formatDate, human, num } from "@assess/utils";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileStack, Plus, Ruler, Settings2, Shuffle, Trash2, Wand2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { fieldErrors, message } from "../../lib/errors";
import { QueryView, Status } from "../../lib/ui";

interface CoverageRow { dimension: string; value: string; target: number; actual: number; status: "ok" | "under" | "over" }
interface Assessment {
  id: string; name: string; kind: string; delivery: string; weight_pct: string; total_marks: string; duration_min: number | null; pass_mark_pct: string;
  status: string; exam_on: string | null; ai_suggestions_enabled: boolean; config: Record<string, unknown>; row_version: number; is_supplementary: boolean;
  subject: { subject_id: string; department: string; code: string; name: string; requires_external_moderation: boolean };
  subject_weights_total: string;
  papers: Array<{ id: string; form_code: string; status: string; title: string; version: number; memo_complete: boolean; coverage: { rows: CoverageRow[]; within_tolerance: boolean } | null }>;
  can: { update: boolean; blueprint: boolean; assemble: boolean };
}
interface Blueprint {
  tolerance_pct: string; exclusion_years: number; total_marks: string; rules: Array<{ dimension: string; value: string; target_marks: string }>;
  coverage: CoverageRow[]; gaps: unknown[]; over: unknown[]; within_tolerance: boolean; bank_available: Record<string, Record<string, number>>;
}

const DIMS: Record<string, string> = { topic: "Topic", outcome: "Outcome", cognitive_level: "Cognitive level", item_type: "Item type" };

/** A-08: one assessment. Settings, the blueprint with live coverage from the bank, and its papers. */
export function AssessmentPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["assessments", id], queryFn: () => get<Assessment>(`/assessments/${id}`) });
  return <QueryView query={q}>{(a) => <View a={a} />}</QueryView>;
}

function View({ a }: { a: Assessment }) {
  const [editing, setEditing] = useState(false);
  const [assemble, setAssemble] = useState(false);
  const tools = (a.config.permitted_tools as string[] | undefined) ?? [];
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        back={<Link to="/assessments" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Assessments</Link>}
        title={<span className="flex flex-wrap items-center gap-2">{a.name}<Status value={a.status} /></span>}
        subtitle={`${a.subject.code} · ${a.subject.name} · ${a.subject.department}`}
        actions={<>
          {a.can.update && <Button variant="secondary" icon={<Settings2 aria-hidden className="size-4" />} onClick={() => setEditing(true)}>Settings</Button>}
          {a.can.assemble && <Button icon={<Wand2 aria-hidden className="size-4" />} onClick={() => setAssemble(true)}>Assemble a paper</Button>}
        </>}
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-5">
          <BlueprintCard a={a} />
          <SectionCard title="Papers" icon={FileStack}>
            {a.papers.length === 0 ? (
              <EmptyState title="No paper yet" action={a.can.assemble ? <Button size="sm" onClick={() => setAssemble(true)}>Assemble from the blueprint</Button> : undefined}>
                Assemble a first draft from approved items that match the blueprint, then adjust it by hand.
              </EmptyState>
            ) : (
              <ul className="flex flex-col gap-2">
                {a.papers.map((p) => (
                  <li key={p.id}>
                    <Link to={`/papers/${p.id}`} className="flex min-h-16 items-center gap-4 rounded-lg border border-border p-3 hover:border-border-strong hover:bg-surface-muted/50">
                      <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-primary-soft text-lg font-semibold text-primary">{p.form_code}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{p.title}</span>
                        <span className="block text-sm text-muted">Version {p.version} · {p.memo_complete ? "memo complete" : "memo incomplete"} · {p.coverage?.within_tolerance ? "matches the blueprint" : "outside blueprint tolerance"}</span>
                      </span>
                      <Status value={p.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
        </div>
        <aside className="flex flex-col gap-5">
          <Card className="p-5">
            <DescriptionList items={[
              ["Kind", `${human(a.kind)}${a.is_supplementary ? " (supplementary)" : ""}`],
              ["Delivery", human(a.delivery)],
              ["Exam date", a.exam_on ? formatDate(a.exam_on) : "Not set"],
              ["Total", `${num(a.total_marks)} marks${a.duration_min ? ` · ${a.duration_min} minutes` : ""}`],
              ["Pass mark", `${num(a.pass_mark_pct)}%`],
              ["Weight", <span key="w">{num(a.weight_pct)}% <span className="text-muted">({num(a.subject_weights_total)}% planned for the subject)</span></span>],
              ["Permitted tools", tools.length ? tools.map(human).join(", ") : "None"],
              ["AI marking suggestions", a.ai_suggestions_enabled ? "On, marker confirms each" : "Off"],
              ["External moderation", a.subject.requires_external_moderation ? "Required" : "Not required"],
            ]} />
          </Card>
        </aside>
      </div>
      {editing && <SettingsDialog a={a} onClose={() => setEditing(false)} />}
      {assemble && <AssembleDialog a={a} onClose={() => setAssemble(false)} />}
    </div>
  );
}

function BlueprintCard({ a }: { a: Assessment }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["assessments", a.id, "blueprint"], queryFn: () => get<Blueprint>(`/assessments/${a.id}/blueprint`) });
  const [draft, setDraft] = useState<Blueprint["rules"] | null>(null);
  const [tol, setTol] = useState<string>("");
  const save = useMutation({
    mutationFn: () => put(`/assessments/${a.id}/blueprint`, { rules: draft, tolerance_pct: tol || q.data?.tolerance_pct, exclusion_years: q.data?.exclusion_years }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["assessments", a.id] }); setDraft(null); toast("Blueprint saved"); },
  });
  if (!q.data) return <SectionCard title="Blueprint" icon={Ruler}><p className="text-sm text-muted">{q.isError ? message(q.error) : "Loading…"}</p></SectionCard>;
  const bp = q.data;
  const rules = draft ?? bp.rules;
  const total = rules.reduce((s, r) => s + (r.dimension === "topic" ? Number(r.target_marks) || 0 : 0), 0);
  const covered = new Map(bp.coverage.map((c) => [`${c.dimension}:${c.value}`, c]));
  const max = Math.max(1, ...bp.coverage.map((c) => Math.max(c.target, c.actual)));

  return (
    <SectionCard title="Blueprint" icon={Ruler} action={
      a.can.blueprint && !draft ? <Button size="sm" variant="secondary" onClick={() => { setDraft(bp.rules.map((r) => ({ ...r }))); setTol(bp.tolerance_pct); }}>Edit</Button>
        : bp.within_tolerance ? <Badge tone="success">Paper matches</Badge> : <Badge tone="warning">Gaps</Badge>
    }>
      <p className="mb-4 text-sm text-muted">Target marks per topic, outcome and level. Papers must land within ±{num(bp.tolerance_pct)}% of each target. Items used in the last {bp.exclusion_years} years are left out when assembling.</p>
      {draft ? (
        <div className="flex flex-col gap-3">
          {save.isError && <Alert tone="danger">{message(save.error)}</Alert>}
          <div className="hidden grid-cols-[150px_1fr_110px_40px] gap-2 text-xs font-semibold uppercase tracking-wider text-subtle sm:grid"><span>Dimension</span><span>Value</span><span>Marks</span><span /></div>
          {draft.map((r, i) => {
            const upd = (o: Partial<typeof r>) => setDraft(draft.map((x, j) => (j === i ? { ...x, ...o } : x)));
            const options = Object.keys(bp.bank_available[r.dimension] ?? {});
            return (
              <div key={i} className="grid grid-cols-2 gap-2 sm:grid-cols-[150px_1fr_110px_40px]">
                <Select aria-label="Dimension" value={r.dimension} onChange={(e) => upd({ dimension: e.target.value, value: "" })}>{Object.entries(DIMS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
                <Input aria-label="Value" list={`bp-${r.dimension}`} value={r.value} onChange={(e) => upd({ value: e.target.value })} />
                <datalist id={`bp-${r.dimension}`}>{options.map((o) => <option key={o} value={o} />)}</datalist>
                <Input aria-label="Target marks" inputMode="decimal" value={r.target_marks} onChange={(e) => upd({ target_marks: e.target.value })} />
                <Button size="sm" variant="ghost" aria-label="Remove rule" onClick={() => setDraft(draft.filter((_, j) => j !== i))}><Trash2 className="size-4" /></Button>
              </div>
            );
          })}
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" variant="secondary" icon={<Plus aria-hidden className="size-4" />} onClick={() => setDraft([...draft, { dimension: "topic", value: "", target_marks: "5" }])}>Add rule</Button>
            <label className="flex items-center gap-2 text-sm">Tolerance ±<Input className="w-20" inputMode="decimal" value={tol} onChange={(e) => setTol(e.target.value)} aria-label="Tolerance percent" />%</label>
            <span className={cx("ml-auto text-sm tabular-nums", total === Number(a.total_marks) ? "text-success" : "text-warning")}>Topics total {num(total)} of {num(a.total_marks)}</span>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDraft(null)}>Cancel</Button>
            <Button loading={save.isPending} onClick={() => save.mutate()}>Save blueprint</Button>
          </div>
        </div>
      ) : rules.length === 0 ? (
        <EmptyState title="No blueprint yet">Set target marks per topic before assembling a paper.</EmptyState>
      ) : (
        <div className="flex flex-col gap-5">
          {Object.keys(DIMS).map((dim) => {
            const rows = rules.filter((r) => r.dimension === dim);
            if (!rows.length) return null;
            return (
              <div key={dim}>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-subtle">{DIMS[dim]}</p>
                <ul className="flex flex-col gap-2.5">
                  {rows.map((r) => {
                    const c = covered.get(`${dim}:${r.value}`);
                    const target = Number(r.target_marks);
                    const bank = bp.bank_available[dim]?.[r.value] ?? 0;
                    return (
                      <li key={r.value} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 sm:grid-cols-[180px_minmax(0,1fr)_auto]">
                        <span className="truncate text-sm font-medium">{human(r.value)}</span>
                        <span className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto">
                          <span className="relative block h-2.5 rounded-full bg-surface-muted">
                            <span className={cx("absolute inset-y-0 left-0 rounded-full", c?.status === "ok" ? "bg-primary" : c?.status === "over" ? "bg-highlight" : "bg-warning")}
                              style={{ width: `${Math.min(100, ((c?.actual ?? 0) / max) * 100)}%` }} />
                            <span className="absolute -top-1 h-4.5 w-0.5 rounded bg-text" style={{ left: `${(target / max) * 100}%` }} aria-hidden />
                          </span>
                        </span>
                        <span className="text-right text-sm tabular-nums text-muted">
                          {c ? <><span className="font-semibold text-text">{num(c.actual, 0)}</span> / {num(target, 0)}</> : num(target, 0)}
                          <span className={cx("ml-2 text-xs", bank < target ? "font-semibold text-danger" : "text-subtle")} title="Marks available in approved items">bank {num(bank, 0)}</span>
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
          <p className="text-xs text-subtle">Bars show the current paper against each target (the dark tick). “Bank” is how many marks of approved, unexposed items exist for that row.</p>
        </div>
      )}
    </SectionCard>
  );
}

function SettingsDialog({ a, onClose }: { a: Assessment; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({
    name: a.name, duration_min: String(a.duration_min ?? ""), pass_mark_pct: String(Number(a.pass_mark_pct)), exam_on: a.exam_on ?? "",
    ai: a.ai_suggestions_enabled, tools: ((a.config.permitted_tools as string[]) ?? []), allow_paste: !!a.config.allow_paste,
  });
  const m = useMutation({
    mutationFn: () => put(`/assessments/${a.id}`, {
      name: f.name, duration_min: f.duration_min ? Number(f.duration_min) : null, pass_mark_pct: f.pass_mark_pct, exam_on: f.exam_on || null,
      ai_suggestions_enabled: f.ai, config: { ...a.config, permitted_tools: f.tools, allow_paste: f.allow_paste },
    }, { ifMatch: a.row_version }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["assessments"] }); toast("Settings saved"); onClose(); },
  });
  const e = fieldErrors(m.error);
  const toggle = (t: string) => setF((p) => ({ ...p, tools: p.tools.includes(t) ? p.tools.filter((x) => x !== t) : [...p.tools, t] }));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Assessment settings" wide
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {m.isError && <div className="sm:col-span-2"><Alert tone="danger">{message(m.error)}</Alert></div>}
        <Field label="Name" required error={e.name} className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={(ev) => setF({ ...f, name: ev.target.value })} />}</Field>
        <Field label="Duration (minutes)" error={e.duration_min}>{(p) => <Input {...p} inputMode="numeric" value={f.duration_min} onChange={(ev) => setF({ ...f, duration_min: ev.target.value })} />}</Field>
        <Field label="Pass mark (%)" error={e.pass_mark_pct}>{(p) => <Input {...p} inputMode="decimal" value={f.pass_mark_pct} onChange={(ev) => setF({ ...f, pass_mark_pct: ev.target.value })} />}</Field>
        <Field label="Exam date" error={e.exam_on}>{(p) => <Input {...p} type="date" value={f.exam_on} onChange={(ev) => setF({ ...f, exam_on: ev.target.value })} />}</Field>
        <fieldset className="sm:col-span-2">
          <legend className="mb-2 text-sm font-medium">Tools candidates may use in the exam client</legend>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {["calculator_basic", "calculator_scientific", "formula_sheet", "notes"].map((t) => <Checkbox key={t} label={human(t)} checked={f.tools.includes(t)} onChange={() => toggle(t)} />)}
          </div>
        </fieldset>
        <div className="flex flex-col gap-2 sm:col-span-2">
          <Checkbox label="Allow pasting into answers" checked={f.allow_paste} onChange={(ev) => setF({ ...f, allow_paste: ev.target.checked })} />
          <Checkbox label="Offer AI marking suggestions to markers (they confirm every mark)" checked={f.ai} onChange={(ev) => setF({ ...f, ai: ev.target.checked })} />
        </div>
      </div>
    </Dialog>
  );
}

function AssembleDialog({ a, onClose }: { a: Assessment; onClose: () => void }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const toast = useToast();
  const used = new Set(a.papers.map((p) => p.form_code));
  const [form, setForm] = useState(["A", "B", "C", "D"].find((c) => !used.has(c)) ?? "A");
  const [keep, setKeep] = useState(true);
  const m = useMutation({
    mutationFn: () => post<{ paper_id: string; within_tolerance: boolean }>(`/assessments/${a.id}/papers/assemble`, { form_code: form, keep_locked: keep, seed: Math.floor(Math.random() * 1e6) }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["assessments"] }); toast(r.within_tolerance === false ? "Draft assembled, with gaps to fill by hand" : "Draft paper assembled"); nav(`/papers/${r.paper_id}`); },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Assemble a paper from the blueprint"
      description="Approved items are chosen to meet each target. Recently exposed items are skipped. You can change anything afterwards."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} icon={<Shuffle aria-hidden className="size-4" />} onClick={() => m.mutate()}>Assemble</Button></>}>
      <div className="flex flex-col gap-4">
        {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
        <Field label="Form" hint="Use different forms when candidates write in shifts.">
          {(p) => <Select {...p} value={form} onChange={(e) => setForm(e.target.value)}>{["A", "B", "C", "D"].map((c) => <option key={c} value={c}>Form {c}{used.has(c) ? " (replace draft)" : ""}</option>)}</Select>}
        </Field>
        <Checkbox label="Keep items I have locked on the existing draft" checked={keep} onChange={(e) => setKeep(e.target.checked)} />
      </div>
    </Dialog>
  );
}
